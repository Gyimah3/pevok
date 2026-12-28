"""Short, safe queries in the style of Django. See docs/queries.md.

    recent = Query(Interview).filter(created_at__gte=monday).load("answers")
    page = await recent.order_by("-created_at").page(db, size=20)

Related rows are read only when `load` names them. Anything else fails at once,
so a loop can never quietly run one more query for every row.
"""

import base64
import binascii
import operator
from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from typing import Any, Self

from pydantic import TypeAdapter, ValidationError
from sqlalchemy import ColumnElement, Select, and_, exists, func, inspect, select, tuple_
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import QueryableAttribute, joinedload, load_only, raiseload, selectinload

from pevok.db.tables import Base

MAX_PAGE = 100

LOOKUPS: dict[str, Callable[[Any, Any], ColumnElement[bool]]] = {
    "exact": operator.eq,
    "in": lambda column, value: column.in_(value),
    "gt": operator.gt,
    "gte": operator.ge,
    "lt": operator.lt,
    "lte": operator.le,
    "contains": lambda column, value: column.contains(value, autoescape=True),
    "icontains": lambda column, value: column.icontains(value, autoescape=True),
    "startswith": lambda column, value: column.startswith(value, autoescape=True),
    "istartswith": lambda column, value: column.istartswith(value, autoescape=True),
    "isnull": lambda column, value: column.is_(None) if value else column.is_not(None),
}


class BadQuery(ValueError):
    """The query asks for something that does not exist or is not allowed."""


def _column(model: type[Base], name: str) -> QueryableAttribute[Any]:
    if name not in inspect(model).column_attrs:
        raise BadQuery(f"{model.__name__} has no column {name!r}")
    found: QueryableAttribute[Any] = getattr(model, name)
    return found


def _condition(model: type[Base], path: list[str], value: Any) -> ColumnElement[bool]:
    name, *rest = path
    relation = inspect(model).relationships.get(name)
    if relation is None:
        column = _column(model, name)
        lookup = rest[0] if rest else "exact"
        if len(rest) > 1 or lookup not in LOOKUPS:
            raise BadQuery(f"{model.__name__}.{name} has no lookup {'__'.join(rest)!r}")
        return LOOKUPS[lookup](column, value)
    if not rest:
        raise BadQuery(f"Name a column of {model.__name__}.{name}")
    inner = _condition(relation.mapper.class_, rest, value)
    link = getattr(model, name)
    # EXISTS instead of a join, so a row with many matches still appears once.
    matches: ColumnElement[bool] = link.any(inner) if relation.uselist else link.has(inner)
    return matches


def where(model: type[Base], **lookups: Any) -> ColumnElement[bool]:
    """A condition to combine with others, for example with SQLAlchemy's `or_`."""
    return and_(True, *(_condition(model, key.split("__"), v) for key, v in lookups.items()))


@dataclass(frozen=True)
class Page[M: Base]:
    rows: Sequence[M]
    next: str | None
    """Give this back as `after` to get the next page. None on the last page."""


@dataclass(frozen=True)
class Query[M: Base]:
    """Every method returns a new query, so a query can be shared and built upon."""

    model: type[M]
    _where: tuple[ColumnElement[bool], ...] = ()
    _order: tuple[str, ...] = ()
    _options: tuple[Any, ...] = ()

    def filter(self, *conditions: ColumnElement[bool], **lookups: Any) -> Self:
        added = (*conditions, where(self.model, **lookups)) if lookups else conditions
        return replace(self, _where=(*self._where, *added))

    def exclude(self, **lookups: Any) -> Self:
        # IS NOT TRUE keeps rows whose column is empty. A plain NOT would lose them.
        return replace(self, _where=(*self._where, where(self.model, **lookups).is_not(True)))

    def order_by(self, *fields: str) -> Self:
        for field in fields:
            _column(self.model, field.removeprefix("-"))
        return replace(self, _order=fields)

    def load(self, *relations: str) -> Self:
        """Reads related rows too: one parent by join, many children with one more query."""
        options = []
        for path in relations:
            model: type[Base] = self.model
            option: Any = None
            for name in path.split("__"):
                relation = inspect(model).relationships.get(name)
                if relation is None:
                    raise BadQuery(f"{model.__name__} has no relation {name!r}")
                step = selectinload if relation.uselist else joinedload
                link = getattr(model, name)
                option = step(link) if option is None else getattr(option, step.__name__)(link)
                model = relation.mapper.class_
            options.append(option)
        return replace(self, _options=(*self._options, *options))

    def only(self, *fields: str) -> Self:
        """Reads only these columns. Any other column fails when it is used."""
        columns = [_column(self.model, field) for field in fields]
        return replace(self, _options=(*self._options, load_only(*columns, raiseload=True)))

    async def list(self, db: AsyncSession, *, limit: int) -> Sequence[M]:
        return (await db.scalars(self._select(self._order).limit(limit))).all()

    async def first(self, db: AsyncSession) -> M | None:
        return (await db.scalars(self._select(self._order).limit(1))).first()

    async def count(self, db: AsyncSession) -> int:
        query = select(func.count()).select_from(self.model).where(*self._where)
        return (await db.execute(query)).scalar_one()

    async def exists(self, db: AsyncSession) -> bool:
        query = select(exists(select(1).select_from(self.model).where(*self._where)))
        return (await db.execute(query)).scalar_one()

    async def page(self, db: AsyncSession, *, size: int, after: str | None = None) -> Page[M]:
        """One page, found by where the last one ended.

        Page 5,000 is as fast as page 1, and new rows do not shift the pages.
        """
        if not 1 <= size <= MAX_PAGE:
            raise BadQuery(f"A page has 1 to {MAX_PAGE} rows")
        down = {field.startswith("-") for field in self._order}
        if len(down) > 1:
            raise BadQuery("Pages need every column sorted in the same direction")
        sign = "-" if True in down else ""
        names = [field.removeprefix("-") for field in self._order]
        # The primary key settles ties, so rows with equal values are never lost or repeated.
        names += [c.key for c in inspect(self.model).primary_key if c.key and c.key not in names]
        columns = [_column(self.model, name) for name in names]
        if any(c.property.columns[0].nullable for c in columns):
            raise BadQuery("Pages cannot be sorted by a column that may be empty")

        shape: Any = tuple.__class_getitem__(tuple(c.type.python_type for c in columns))
        marker: TypeAdapter[Any] = TypeAdapter(shape)
        query = self._select([sign + name for name in names])
        if after is not None:
            position = tuple_(*_read(marker, after))
            row = tuple_(*columns)
            query = query.where(row < position if sign else row > position)
        rows = (await db.scalars(query.limit(size + 1))).all()
        if len(rows) <= size:
            return Page(rows, None)
        last = tuple(getattr(rows[size - 1], name) for name in names)
        return Page(rows[:size], base64.urlsafe_b64encode(marker.dump_json(last)).decode())

    def _select(self, order: Sequence[str]) -> Select[M]:
        sorting = [
            _column(self.model, field.removeprefix("-")).desc()
            if field.startswith("-")
            else _column(self.model, field)
            for field in order
        ]
        query = select(self.model).where(*self._where).order_by(*sorting)
        return query.options(raiseload("*"), *self._options)


def _read(marker: TypeAdapter[Any], text: str) -> Any:
    try:
        return marker.validate_json(base64.urlsafe_b64decode(text))
    except (ValidationError, binascii.Error, ValueError):
        raise BadQuery("This page marker is not valid") from None

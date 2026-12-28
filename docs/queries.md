# Asking the database

`pevok.db.query` gives short queries in the style of Django, on top of SQLAlchemy.

```python
recent = Query(Interview).filter(created_at__gte=monday).load("answers")
page = await recent.order_by("-created_at").page(db, size=20)
more = await recent.order_by("-created_at").page(db, size=20, after=page.next)
```

| Write | To get |
|---|---|
| `filter(last_seq=3)` | rows that match. Several lookups mean "and" |
| `filter(answers__text__icontains="sql")` | rows with a matching related row, each only once |
| `exclude(...)` | rows that do not match, including empty ones |
| `filter(or_(where(Interview, ...), where(Interview, ...)))` | either one |
| `load("answers")` | related rows too |
| `only("seq")` | just these columns |
| `list(db, limit=50)`, `first`, `count`, `exists` | the results |
| `page(db, size=20, after=marker)` | one page of a long list |

Lookups: `exact`, `in`, `gt`, `gte`, `lt`, `lte`, `contains`, `icontains`, `startswith`, `istartswith`, `isnull`.

## Rules

1. **No hidden queries.** Reading a relation that was not loaded raises an error. Every new relation in `tables.py` needs `lazy="raise"`, and a test checks this.
2. **No endless lists.** `list` needs a limit. Anything a user scrolls uses `page`.
3. **Sort and filter on an index.** Add one for every column a page sorts by. `contains` and `icontains` cannot use a normal index, so do not search big tables with them.
4. **Never pass web input straight to `filter`.** List the filters an endpoint allows in a Pydantic model, then pass that model's values. Otherwise a visitor could test guesses against private columns.
5. **Always filter by owner** when a table belongs to one employer. The query layer does not do this for you.

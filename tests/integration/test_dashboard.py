from datetime import UTC, datetime, timedelta
from uuid import UUID

from sqlalchemy import update

from pevok.db.engine import Sessions
from pevok.db.tables import Interview
from tests.integration.conftest import StartServer
from tests.integration.helpers import settled
from tests.integration.test_employer_api import answered, employer
from tests.integration.test_query import queries


async def test_the_dashboard(start_server: StartServer, sessions: Sessions) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        empty = await boss.get("/dashboard", days=7, zone="Africa/Accra")
        assert (len(empty["days"]), empty["usual_minutes"], empty["interviews"]) == (7, None, [])
        template = await boss.template()
        await boss.template(title="Never used")
        done, _ = await boss.invite(template)
        await boss.invite(template, "kim@example.com")
        old, _ = await boss.invite(template, "lee@example.com")
        await answered(sessions, done)
        await boss.post(f"/interviews/{done}/decision", forward=True, message="")
        async with sessions.begin() as db:
            long_ago = datetime.now(UTC) - timedelta(days=60)
            await db.execute(
                update(Interview).where(Interview.id == UUID(old)).values(created_at=long_ago)
            )
        await settled(sessions)
        with queries() as asked:
            found = await boss.get("/dashboard", days=7, zone="Africa/Accra")
        assert len(asked) <= 6, asked
        assert found["days"][-1] == {
            "day": datetime.now(UTC).date().isoformat(),
            "invited": 2,
            "finished": 1,
        }
        assert sum(d["invited"] for d in found["days"]) == 2
        assert found["people"] == {"finished": 1, "answering": 0, "waiting": 2}
        assert found["decisions"] == {"forward": 1, "not_now": 0, "review": 0}
        assert [(i["title"], i["finished"], i["invited"]) for i in found["interviews"]] == [
            ("Engineer", 1, 3)
        ]
        for wrong in ({"zone": "Not/AZone"}, {"days": 0}, {"zone": "../etc"}):
            reply = await boss.http.get("/api/employer/dashboard", params=wrong)
            assert reply.status_code == 422, wrong


async def test_finding_an_interview(start_server: StartServer, sessions: Sessions) -> None:
    host = await start_server()
    async with employer(host, sessions) as boss:
        used = await boss.template(title="Night Porter")
        await boss.template(title="Porter 100%")
        await boss.template(title="Cook")
        await boss.invite(used)

        async def titles(**params: str) -> list[str]:
            return [r["title"] for r in (await boss.get("/templates", **params))["rows"]]

        assert await titles(find="porter") == ["Porter 100%", "Night Porter"]
        assert await titles(find="%") == ["Porter 100%"]
        assert await titles(show="open") == ["Night Porter"]
        assert await titles(show="draft", find="porter") == ["Porter 100%"]

import { Do } from "../inside/parts";

export * from "../inside/parts";

/** Links are private: anyone who has one can open the first page. */
export function PrivateLink({ link, name }: { link: string; name: string }) {
  const local = /^https?:\/\/(127\.0\.0\.1|localhost)[:/]/.test(link);
  return (
    <>
      <p>
        Send this to {name} yourself, only to their own email. The first person to open it creates
        the account. We cannot show it again.
      </p>
      <label className="f">
        Private link
        <input readOnly value={link} onFocus={(event) => event.target.select()} />
      </label>
      {local && (
        <p className="s">
          This link only works on this computer. To invite people elsewhere, share Pevok on a public
          address first.
        </p>
      )}
      <div>
        <Do
          className="b p"
          work={() => navigator.clipboard.writeText(link)}
          done={`Link copied. Send it to ${name}`}
          doing="Copying"
        >
          Copy Link
        </Do>
      </div>
    </>
  );
}

export function DaysOpen() {
  return (
    <label className="f">
      The link works for
      <select name="days" defaultValue="7">
        {[1, 3, 7, 14, 30].map((days) => (
          <option key={days} value={days}>
            {days === 1 ? "1 day" : `${days} days`}
          </option>
        ))}
      </select>
    </label>
  );
}

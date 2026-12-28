import { useRef, useState, type FormEvent } from "react";
import { Refused } from "../api";
import { Badge, BrandName, type Company } from "../brand";
import { Button, say } from "../feedback";
import { Icon, Logo } from "../parts";
import { api, type Me, type Settings } from "./client";
import { Do, Problem, useRun } from "./parts";

const WIDEST = 512;
const LARGEST = 400_000;

/** Any picture this browser can open, as a small PNG. Hidden data such as places stays behind. */
async function smallPng(file: File): Promise<Blob> {
  const picture = await createImageBitmap(file).catch(() => {
    throw new Refused("not_a_picture", 0);
  });
  for (let widest = WIDEST; widest >= 64; widest /= 2) {
    const scale = Math.min(1, widest / Math.max(picture.width, picture.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(picture.width * scale));
    canvas.height = Math.max(1, Math.round(picture.height * scale));
    canvas.getContext("2d")!.drawImage(picture, 0, 0, canvas.width, canvas.height);
    const png = await new Promise<Blob | null>((done) => canvas.toBlob(done, "image/png"));
    if (png && png.size <= LARGEST) return png;
  }
  throw new Refused("not_a_picture", 0);
}

export function LogoPicker({
  name,
  logo,
  onChange,
}: Company & { onChange: (logo: string | null) => void }) {
  const { busy, problem, run } = useRun();
  const file = useRef<HTMLInputElement>(null);
  const send = (picked: File) =>
    run(async () => {
      onChange((await api.send<Settings>("/logo", await smallPng(picked))).logo);
      say("Logo saved");
    });
  return (
    <div className="pick">
      <Badge name={name || "?"} logo={logo} />
      <div>
        <b>Logo</b>
        <small>PNG, JPEG or WebP. We make it smaller for you.</small>
      </div>
      <div className="row">
        <Button
          type="button"
          className="b"
          busy={busy}
          doing="Saving"
          onClick={() => file.current?.click()}
        >
          {logo ? "Change Logo" : "Choose Logo"}
        </Button>
        {logo && !busy && (
          <Do
            className="b g"
            doing="Removing"
            done="Logo removed"
            work={async () => {
              await api.remove("/logo");
              onChange(null);
            }}
          >
            Remove
          </Do>
        )}
      </div>
      <input
        ref={file}
        type="file"
        hidden
        aria-label="Logo file"
        accept="image/png,image/jpeg,image/webp"
        onChange={(event) => {
          const picked = event.target.files?.[0];
          event.target.value = "";
          if (picked) void send(picked);
        }}
      />
      <Problem text={problem} />
    </div>
  );
}

/** What a candidate meets first, with this name and logo. */
export const Preview = ({ name, logo }: Company) => (
  <figure className="peek">
    <figcaption>What candidates see</figcaption>
    <div className="sky" aria-hidden="true">
      <BrandName name={name || "Your company"} logo={logo} />
      <div className="job">
        <span className="m">{name || "Your company"}</span>
        <h2>Backend engineer</h2>
        <div className="tags">
          <span className="tag">5 questions</span>
          <span className="tag">Up to 30 minutes</span>
        </div>
      </div>
    </div>
  </figure>
);

const LATER = "pevok.company.later";
export const wantsCompany = (me: Me) => !me.company && !localStorage.getItem(LATER);

/** Once, right after the first account is made. */
export function YourCompany({ me, onMe }: { me: Me; onMe: (me: Me) => void }) {
  const [name, setName] = useState(me.name);
  const [company, setCompany] = useState("");
  const [logo, setLogo] = useState(me.logo);
  const { busy, problem, run } = useRun();
  function save(event: FormEvent) {
    event.preventDefault();
    void run(async () => {
      if (name.trim() !== me.name) await api.put("/account/name", { name: name.trim() });
      await api.put("/settings", { company: company.trim() });
      onMe(await api.get<Me>(""));
      say("Saved. You can change this in Settings");
    });
  }
  return (
    <main className="solo sky">
      <header>
        <Logo />
      </header>
      <form className="yours" onSubmit={save}>
        <div className="stack">
          <h1>Make it yours</h1>
          <p className="m">Candidates see your company&rsquo;s name and logo, not ours.</p>
          <div className="card">
            <label className="f">
              Your name
              <input
                value={name}
                maxLength={100}
                autoComplete="name"
                autoFocus
                onChange={(event) => setName(event.target.value)}
              />
            </label>
            <label className="f">
              Company name
              <input
                value={company}
                maxLength={200}
                autoComplete="organization"
                required
                onChange={(event) => setCompany(event.target.value)}
              />
            </label>
            <LogoPicker name={company} logo={logo} onChange={setLogo} />
            <Problem text={problem} />
            <Button className="b p wide" busy={busy} disabled={!company.trim()} doing="Saving">
              Continue
              <Icon name="right" />
            </Button>
            <button
              type="button"
              className="b g"
              onClick={() => {
                localStorage.setItem(LATER, "1");
                onMe({ ...me, logo });
              }}
            >
              Do This Later
            </button>
          </div>
        </div>
        <Preview name={company} logo={logo} />
      </form>
    </main>
  );
}

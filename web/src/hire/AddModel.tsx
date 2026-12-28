import { useEffect, useRef, useState } from "react";
import { explain, Refused } from "../api";
import { Button, say } from "../feedback";
import { Icon } from "../parts";
import { api, noticeSignOut, type Save, type Settings } from "./client";
import { Dialog, Choices, Problem } from "./parts";
import "./add-model.css";

type Provider = Settings["providers"][number];
interface Catalog {
  models: string[];
  state: string;
  suggested?: string;
  error?: string;
  free?: number;
  memory?: number;
}
interface Result {
  ok: boolean;
  trouble: string;
  seconds: number;
  warm_seconds?: number;
  speed?: string;
}
const order = ["openai", "anthropic", "google_genai", "openrouter", "ollama", "own"];
const title = {
  providers: "Add a model",
  key: "Connect a provider",
  remove: "Remove the key?",
  model: "Choose a model",
  save: "Save the model",
};
const label = (p: Provider) => (p.id === "ollama" ? "Ollama" : p.name);
const source = (p: Provider) =>
  p.source === "server"
    ? "Set on server"
    : p.source === "saved"
      ? "Key saved"
      : p.id === "ollama"
        ? "Find models"
        : p.ready
          ? "Ready"
          : "Needs a key";

export function AddModel({
  chosen,
  save,
  reload,
}: {
  chosen: Settings;
  save: Save;
  reload: () => Promise<unknown>;
}) {
  const [open, setOpen] = useState(false);
  return (
    <>
      <button className="b p add-model" onClick={() => setOpen(true)}>
        <Icon name="plus" />
        Add Model
      </button>
      {open && <Setup chosen={chosen} save={save} reload={reload} close={() => setOpen(false)} />}
    </>
  );
}

function Setup({
  chosen,
  save,
  reload,
  close,
}: {
  chosen: Settings;
  save: Save;
  reload: () => Promise<unknown>;
  close: () => void;
}) {
  const [step, setStep] = useState<keyof typeof title>("providers");
  const [id, pick] = useState("");
  const provider = chosen.providers.find((p) => p.id === id);
  const [catalog, setCatalog] = useState<Catalog>();
  const [name, type] = useState("");
  const [manual, setManual] = useState(false);
  const [result, setResult] = useState<Result>();
  const [selectedSlot, setSlot] = useState<"model" | "backup">(
    chosen.model && !chosen.backup ? "backup" : "model",
  );
  const slot = chosen.model ? selectedSlot : "model";
  const [busy, setBusy] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [progress, setProgress] = useState<number | null>(null);
  const pull = useRef<AbortController | null>(null);
  useEffect(() => () => pull.current?.abort(), []);
  const model = id + ":" + name.trim();
  const local = id === "ollama";
  async function work(action: string, run: () => Promise<void>) {
    setBusy(action);
    setError(null);
    try {
      await run().catch(noticeSignOut);
    } catch (e) {
      if (
        e instanceof Refused &&
        ["key", "busy", "unreachable", "format", "unknown"].includes(e.code)
      )
        setError(explain(new Refused("ai_" + e.code, 0)));
      else setError(explain(e));
    } finally {
      setBusy("");
    }
  }
  async function list(which: string) {
    setStep("model");
    setCatalog(undefined);
    type("");
    const found = await api.get<Catalog>("/settings/models/" + which);
    setCatalog(found);
    setManual(!found.models.length);
    type(found.models[0] ?? "");
  }
  function select(p: Provider) {
    pick(p.id);
    setError(null);
    if (!p.ready && p.id !== "ollama") setStep("key");
    else void work("Finding models", () => list(p.id));
  }
  async function download() {
    const controller = new AbortController();
    pull.current = controller;
    setProgress(0);
    try {
      const response = await fetch("/api/employer/settings/ollama/download", {
        method: "POST",
        headers: { "X-Pevok": "1" },
        signal: controller.signal,
      });
      if (!response.ok || !response.body) throw Error();
      const stream = response.body.pipeThrough(new TextDecoderStream()).getReader();
      let buffer = "";
      while (true) {
        const { done, value } = await stream.read();
        if (done) throw Error();
        buffer += value;
        const lines = buffer.split("\n");
        buffer = lines.pop() ?? "";
        for (const line of lines) {
          const event = JSON.parse(line);
          if (event.error === "upgrade") {
            setError("Update Ollama before downloading this model.");
            return;
          }
          if (event.error) throw Error();
          if (event.status === "ready") {
            await list(id);
            return;
          }
          if (event.total) setProgress(Math.round((100 * event.completed) / event.total));
        }
      }
    } catch {
      setError(
        controller.signal.aborted
          ? "Download stopped."
          : "Download failed. Check Ollama and try again.",
      );
    } finally {
      setProgress(null);
      pull.current = null;
    }
  }
  const offline = local && catalog && !catalog.models.length;
  const back = (
    <button
      type="button"
      className="b"
      disabled={!!busy}
      onClick={() => {
        setError(null);
        setStep(step === "save" ? "model" : "providers");
      }}
    >
      Back
    </button>
  );
  return (
    <Dialog title={title[step]} onClose={close}>
      {step === "providers" ? (
        <>
          <p>Which AI should Pevok use?</p>
          <div className="provider-list">
            {chosen.providers
              .filter((p) => p.id !== "own" || p.ready)
              .sort((a, b) => order.indexOf(a.id) - order.indexOf(b.id))
              .map((p) => (
                <button key={p.id} onClick={() => select(p)}>
                  <span>{label(p)}</span>
                  <small>{source(p)}</small>
                  <span aria-hidden>→</span>
                </button>
              ))}
          </div>
        </>
      ) : (
        provider && (
          <>
            <p className="s">
              {label(provider)} · Step {step === "model" ? 3 : step === "save" ? 4 : 2} of 4
            </p>
            {(step === "key" || step === "remove") && (
              <form
                className="stack"
                onSubmit={(e) => {
                  e.preventDefault();
                  const form = e.currentTarget;
                  const fields = new FormData(form);
                  const remove = step === "remove";
                  void work(remove ? "Removing" : "Checking key", async () => {
                    await api.post("/settings/ai-key", {
                      provider: id,
                      key: remove ? null : fields.get("key"),
                      code: fields.get("code"),
                    });
                    form.reset();
                    await reload();
                    say(remove ? "Key removed" : "Key saved");
                    if (remove) setStep("providers");
                    else await list(id);
                  });
                }}
              >
                {step === "key" ? (
                  <>
                    <label className="f">
                      API key
                      <input
                        type="password"
                        name="key"
                        required
                        maxLength={4096}
                        autoComplete="new-password"
                        disabled={!isSecureContext || !!busy}
                      />
                    </label>
                    <p className="s">
                      {isSecureContext
                        ? "Pevok checks the key and saves it encrypted. You won’t see it again."
                        : "Open Pevok over HTTPS or on localhost to enter a key."}
                    </p>
                  </>
                ) : (
                  <p>Models using this key will stop working until you add another one.</p>
                )}
                <label className="f">
                  Authenticator code
                  <input
                    name="code"
                    inputMode="numeric"
                    autoComplete="one-time-code"
                    required
                    pattern="[0-9]{6}"
                  />
                  <small>Use a fresh 6-digit code.</small>
                </label>
                <div className="row">
                  {back}
                  <Button
                    className="b p last"
                    disabled={!isSecureContext || !!busy}
                    busy={!!busy}
                    doing={busy}
                  >
                    {step === "remove" ? "Remove Key" : "Check and Save Key"}
                  </Button>
                </div>
              </form>
            )}
            {step === "model" && (
              <>
                {busy === "Finding models" && <p role="status">Finding models…</p>}
                {provider.source === "saved" && (
                  <div className="row">
                    <span className="sp">Key saved</span>
                    {(["key", "remove"] as const).map((action) => (
                      <button
                        key={action}
                        className="b"
                        disabled={!!busy}
                        onClick={() => {
                          setError(null);
                          setStep(action);
                        }}
                      >
                        {action === "key" ? "Replace" : "Remove"}
                      </button>
                    ))}
                  </div>
                )}
                {id === "own" && provider.source === "none" && (
                  <button className="b" disabled={!!busy} onClick={() => setStep("key")}>
                    Add Optional Key
                  </button>
                )}
                {offline && (
                  <>
                    <p>
                      {catalog.state === "empty"
                        ? "Ollama is running, with no models yet."
                        : catalog.state === "stopped"
                          ? "Open Ollama, then check again."
                          : "Pevok can’t reach Ollama. Open it or install it first."}
                    </p>
                    {catalog.error === "memory" && (
                      <p>Try a smaller model or another provider. This model needs more memory.</p>
                    )}
                    {catalog.error === "space" && <p>Free up at least 4 GB of disk space.</p>}
                    {catalog.suggested && (
                      <p>
                        <b>{catalog.suggested}</b> · 4 GB
                      </p>
                    )}
                    {progress !== null ? (
                      <div className="row">
                        <progress className="sp" max="100" value={progress} />
                        {progress}%
                        <button className="b" onClick={() => pull.current?.abort()}>
                          Stop
                        </button>
                      </div>
                    ) : (
                      <div className="row">
                        <a href="https://ollama.com/download" target="_blank" rel="noreferrer">
                          Get Ollama
                        </a>
                        <button className="b" disabled={!!busy} onClick={() => select(provider)}>
                          Check Again
                        </button>
                        {catalog.suggested && (
                          <button
                            className="b p"
                            disabled={!!busy}
                            onClick={() => void work("Downloading", download)}
                          >
                            Download
                          </button>
                        )}
                      </div>
                    )}
                  </>
                )}
                {catalog && !offline && (
                  <>
                    {catalog.error && <p>Couldn’t read the list. Type the model name instead.</p>}
                    {manual ? (
                      <label className="f">
                        Model name
                        <input
                          disabled={!!busy}
                          value={name}
                          onChange={(e) => type(e.target.value)}
                          autoComplete="off"
                          maxLength={199 - id.length}
                        />
                      </label>
                    ) : (
                      <label className="f">
                        Choose a model
                        <select
                          disabled={!!busy}
                          value={name}
                          onChange={(e) => type(e.target.value)}
                        >
                          {catalog.models.map((m) => (
                            <option key={m}>{m}</option>
                          ))}
                        </select>
                      </label>
                    )}
                    {!!catalog.models.length && (
                      <button
                        className="b"
                        disabled={!!busy}
                        onClick={() => {
                          type(manual ? (catalog.models[0] ?? "") : "");
                          setManual(!manual);
                        }}
                      >
                        {manual ? "Choose from List" : "Type a Name"}
                      </button>
                    )}
                    <p className="s">
                      {local && !/:(.*-)?cloud$/i.test(name)
                        ? "Pevok sends a made-up answer twice to measure the wait."
                        : "Pevok sends one made-up answer. Your provider may charge for this test."}
                    </p>
                  </>
                )}
                <div className="row">
                  {back}
                  {catalog && !offline && (
                    <Button
                      className="b p last"
                      busy={!!busy}
                      doing={busy}
                      disabled={!name.trim() || /\s/.test(name.trim())}
                      onClick={() =>
                        void work("Testing", async () => {
                          const test = await api.post<Result>("/settings/ai-test", { model });
                          void reload();
                          if (!test.ok) throw new Refused("ai_" + test.trouble, 0);
                          setResult(test);
                          setStep("save");
                        })
                      }
                    >
                      Test Model
                    </Button>
                  )}
                </div>
              </>
            )}
            {step === "save" && result && (
              <>
                <b className="model-name">{name}</b>
                <div className="model-result">
                  {result.speed === "fast"
                    ? "Fast enough"
                    : result.speed === "slow"
                      ? "Slow. Candidates will wait between questions."
                      : result.speed === "too_slow"
                        ? "Too slow. Try a smaller model or another provider."
                        : "It works"}{" "}
                  · {result.seconds} s
                  {result.warm_seconds != null && <> first, {result.warm_seconds} s on repeat</>}
                </div>
                {result.speed && <p className="s">A busy interview day may be slower.</p>}
                {chosen.model ? (
                  <>
                    <p>Use it as</p>
                    <Choices<"model" | "backup">
                      look="seg full"
                      label="Use it as"
                      options={[
                        ["model", "Main"],
                        ["backup", "Backup"],
                      ]}
                      value={slot}
                      onChange={(next) => {
                        if (!busy) setSlot(next);
                      }}
                    />
                  </>
                ) : (
                  <p>This will be your Main AI.</p>
                )}
                {chosen[slot] && <p className="s model-name">Replaces {chosen[slot]}.</p>}
                {slot === "backup" && <p className="s">Takes over when Main fails.</p>}
                {model === chosen[slot === "backup" ? "model" : "backup"] && (
                  <p className="s">Choose a different model for Main and Backup.</p>
                )}
                <p className="s">Candidates’ answers go only to companies they agreed to.</p>
                <div className="row">
                  {back}
                  <Button
                    className="b p last"
                    busy={!!busy}
                    doing={busy}
                    disabled={model === chosen[slot === "backup" ? "model" : "backup"]}
                    onClick={() =>
                      void work("Saving", async () => {
                        await save({ [slot]: model });
                        say(slot === "model" ? "Main AI saved" : "Backup saved");
                        close();
                      })
                    }
                  >
                    Save
                  </Button>
                </div>
              </>
            )}
          </>
        )
      )}
      <Problem text={error} />
    </Dialog>
  );
}

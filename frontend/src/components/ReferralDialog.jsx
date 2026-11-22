import { useSessionDraft } from "../hooks/useSessionDraft";
import { draftKey } from "../drafts";
import { useEffect, useRef, useState } from "react";
import {
  referralSections,
  emptySections,
  sectionsFromSummary,
  referralDocument,
  referralPlainText,
} from "../referralTemplate";
function validScreenshot(image) {
  return (
    image &&
    Number.isInteger(image.id) &&
    typeof image.filename === "string" &&
    ["customer", "support"].includes(image.source) &&
    typeof image.url === "string" &&
    image.url.startsWith("/api/tickets/screenshots/")
  );
}
function mergeScreenshots(current, incoming) {
  const items = [
    ...(Array.isArray(current) ? current : []),
    ...(Array.isArray(incoming) ? incoming : []),
  ].filter(validScreenshot);
  return Array.from(new Map(items.map((image) => [image.id, image])).values());
}
function ScreenshotPreview({ image }) {
  const [failed, setFailed] = useState(false);
  return (
    <a href={image.url} target="_blank" rel="noreferrer" className="block">
      {failed ? (
        <span className="grid h-24 place-content-center bg-slate-50 p-3 text-center text-xs text-slate-600">
          Preview unavailable. Open image to retry.
        </span>
      ) : (
        <img
          src={image.url}
          alt={image.filename}
          className="h-24 w-full bg-slate-50 object-contain"
          loading="lazy"
          onError={() => setFailed(true)}
        />
      )}
      <span className="block truncate border-t border-slate-100 px-2 py-2 text-xs text-slate-600">
        {image.filename}
      </span>
    </a>
  );
}

export default function ReferralDialog({
  ticket,
  api,
  account,
  onClose,
  onSent,
}) {
  const scrollArea = useRef(null);
  const fileInput = useRef(null);
  const uploadButton = useRef(null);
  const dialog = useRef(null);
  const [name, setName, clearName] = useSessionDraft(
    draftKey(account, "referral-name", ticket.id),
    ticket.customer_name || "",
  );
  const [company, setCompany, clearCompany] = useSessionDraft(
    draftKey(account, "referral-company", ticket.id),
    ticket.customer_company || "",
  );
  const [sections, setSections, clearSections, draftStorageAvailable] =
    useSessionDraft(
      draftKey(account, "referral-sections", ticket.id),
      emptySections(),
    );
  const [urls, setUrls, clearUrls] = useSessionDraft(
    draftKey(account, "referral-urls", ticket.id),
    [""],
  );
  const [images, setImages] = useState([]),
    [imageBusy, setImageBusy] = useState(false);
  const [busy, setBusy] = useState(false),
    [generating, setGenerating] = useState(false),
    [error, setError] = useState(""),
    [note, setNote] = useState("");
  useEffect(() => {
    dialog.current.showModal();
    let alive = true;
    setImageBusy(true);
    api
      .importCustomerScreenshots(ticket.id)
      .then((data) => {
        if (alive) {
          setImages((current) => mergeScreenshots(current, data?.results));
          if (data.import_failed)
            setNote(
              "Some customer images could not be loaded. You can retry loading them.",
            );
        }
      })
      .catch(() => {
        if (alive)
          setNote(
            "Customer images could not be loaded. Try again before sending.",
          );
      })
      .finally(() => {
        if (alive) setImageBusy(false);
      });
    return () => {
      alive = false;
    };
  }, [api, ticket.id]);
  function close() {
    if (busy || generating || imageBusy) return;
    onClose();
  }
  async function generate() {
    if (generating || busy) return;
    if (
      Object.values(sections).some((value) => value.trim()) &&
      !window.confirm("Replace the issue draft with an AI summary?")
    )
      return;
    setGenerating(true);
    setError("");
    try {
      const data = await api.summarizeEngineering(ticket.id);
      setSections(sectionsFromSummary(data));
      setNote(
        `Draft prepared from ${data.message_count} messages. Review before sending.`,
      );
    } catch (err) {
      setError(
        err.code === "ai_quota_exceeded"
          ? "Your company has reached today's AI limit. You can complete this form manually."
          : err.code === "ai_rate_limited"
            ? "The AI provider is busy or its quota is exhausted. Try later or write the brief manually."
            : "AI draft unavailable. You can write the issue manually; your draft has been kept.",
      );
    } finally {
      setGenerating(false);
    }
  }
  async function upload(event) {
    const uploadScroll = scrollArea.current?.scrollTop || 0;
    const files = Array.from(event.target.files || []);
    event.target.value = "";
    if (!files.length) return;
    setImageBusy(true);
    setError("");
    try {
      for (const file of files) {
        if (
          !["image/png", "image/jpeg", "image/webp"].includes(file.type) ||
          file.size > 5 * 1024 * 1024
        )
          throw Error();
        const data = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result).split(",")[1]);
          reader.onerror = reject;
          reader.readAsDataURL(file);
        });
        const saved = await api.uploadScreenshot(ticket.id, {
          filename: file.name,
          mime_type: file.type,
          data,
        });
        if (!validScreenshot(saved)) {
          // The file may already be stored even when the response is incomplete.
          const listing = await api.ticketScreenshots(ticket.id);
          setImages((current) => mergeScreenshots(current, listing?.results));
          setNote(
            "Images refreshed from the ticket. Check the uploaded file before sending.",
          );
        } else {
          setImages((current) => mergeScreenshots(current, [saved]));
        }
      }
    } catch {
      setError(
        "Could not upload an image. Use PNG, JPEG or WebP up to 5 MB, maximum 10 support images.",
      );
    } finally {
      setImageBusy(false);
      requestAnimationFrame(() => {
        if (scrollArea.current) scrollArea.current.scrollTop = uploadScroll;
        uploadButton.current?.focus({ preventScroll: true });
      });
    }
  }
  async function send(event) {
    event.preventDefault();
    if (busy || generating || imageBusy) return;
    setBusy(true);
    setError("");
    try {
      await api.referEngineering(ticket.id, referralPlainText(sections), {
        description_doc: referralDocument(sections),
        customer_name: name,
        customer_company: company,
        linked_urls: urls.map((url) => url.trim()).filter(Boolean),
      });
      clearName();
      clearCompany();
      clearSections();
      clearUrls();
      onSent();
    } catch {
      setError(
        "Referral could not be sent. Check the issue text and URLs; your draft is preserved.",
      );
      setBusy(false);
    }
  }
  function gallery(source) {
    const rows = images.filter((image) => image.source === source);
    return rows.length ? (
      <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3">
        {rows.map((image) => (
          <li
            key={image.id}
            className="overflow-hidden rounded-lg border border-slate-200 bg-white"
          >
            <ScreenshotPreview image={image} />
          </li>
        ))}
      </ul>
    ) : (
      <p className="text-xs leading-6 text-slate-500">
        {source === "customer"
          ? "No customer screenshots found in the imported conversation."
          : "Add screenshots to help engineering reproduce the issue."}
      </p>
    );
  }
  return (
    <dialog
      ref={dialog}
      aria-labelledby="referral-title"
      onCancel={(event) => {
        event.preventDefault();
        close();
      }}
      className="fixed inset-0 m-auto h-[90dvh] max-h-[900px] w-[calc(100%_-_24px)] max-w-[960px] overflow-hidden rounded-2xl border border-slate-200 bg-white p-0 text-slate-900 shadow-2xl backdrop:bg-slate-950/45"
    >
      <form onSubmit={send} className="flex h-full min-h-0 flex-col">
        <header className="flex shrink-0 items-start justify-between gap-4 border-b border-slate-200 px-5 py-4 sm:px-7">
          <div>
            <p className="text-[10px] font-semibold uppercase tracking-widest text-sky-800">
              Engineering handoff | Support #{ticket.id}
            </p>
            <h2 id="referral-title" className="mt-1 text-xl font-semibold">
              Refer to engineering
            </h2>
            <p className="mt-1 text-xs text-slate-500">
              {draftStorageAvailable
                ? "Your draft is kept in this tab. Nothing is sent until you submit."
                : "Keep this window open: draft storage is unavailable."}
            </p>
          </div>
          <button
            type="button"
            aria-label="Close referral"
            className="rounded p-2 text-slate-600 hover:bg-slate-100"
            disabled={busy || generating || imageBusy}
            onClick={close}
          >
            Close
          </button>
        </header>
        <div
          ref={scrollArea}
          data-testid="referral-scroll"
          className="min-h-0 flex-1 space-y-7 overflow-y-auto overscroll-contain bg-slate-50/60 px-5 py-5 sm:px-7"
          style={{ overflowAnchor: "none" }}
        >
          <p className="text-sm font-medium text-slate-800">{ticket.subject}</p>
          <section aria-labelledby="referral-customer">
            <h3 id="referral-customer" className="mb-3 text-lg font-bold">
              Customer details
            </h3>
            <div className="grid gap-3 rounded-xl border border-slate-200 bg-white p-4 sm:grid-cols-3">
              <label className="text-xs font-medium text-slate-600">
                Company
                <input
                  className="mt-2 w-full rounded-lg border border-slate-300 px-3 py-2.5 text-sm"
                  maxLength={200}
                  value={company}
                  onChange={(event) => setCompany(event.target.value)}
                  placeholder="Enter company name"
                  disabled={busy}
                />
              </label>
              <label className="text-xs font-medium text-slate-600">
                Customer name
                <input
                  className="mt-2 w-full rounded-lg border border-slate-300 px-3 py-2.5 text-sm"
                  maxLength={200}
                  value={name}
                  onChange={(event) => setName(event.target.value)}
                  placeholder="Enter customer name"
                  disabled={busy}
                />
              </label>
              <label className="text-xs font-medium text-slate-600">
                Customer email
                <input
                  className="mt-2 w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2.5 text-sm text-slate-600"
                  value={ticket.customer_email}
                  readOnly
                />
              </label>
            </div>
          </section>
          <section aria-labelledby="referral-issue" className="space-y-4">
            <div className="flex flex-wrap items-center justify-between gap-3">
              <div>
                <h3 id="referral-issue" className="text-lg font-bold">
                  Investigation brief
                </h3>
                <p className="mt-1 text-xs leading-5 text-slate-600">
                  Fixed sections. Complete the details below; each line is sent
                  as a bullet point.
                </p>
              </div>
              <button
                type="button"
                className="btn-secondary"
                disabled={busy || generating}
                onClick={generate}
              >
                {generating ? "Preparing draft..." : "Draft with AI"}
              </button>
            </div>
            <div className="space-y-4 rounded-xl border border-slate-200 bg-white p-4 sm:p-5">
              {referralSections.map((section) => (
                <div key={section.key}>
                  <label
                    htmlFor={`referral-${section.key}`}
                    className="mb-1 block text-base font-bold text-slate-900"
                  >
                    {section.title}
                    {section.required && (
                      <span className="ms-1 text-xs font-normal text-slate-500">
                        (required)
                      </span>
                    )}
                  </label>
                  <p
                    id={`hint-${section.key}`}
                    className="mb-2 text-xs text-slate-500"
                  >
                    {section.hint}
                  </p>
                  <textarea
                    id={`referral-${section.key}`}
                    aria-label={section.title}
                    aria-describedby={`hint-${section.key}`}
                    required={section.required}
                    rows={section.required ? 4 : 3}
                    maxLength={4000}
                    disabled={busy || generating}
                    value={sections[section.key]}
                    onChange={(event) =>
                      setSections((current) => ({
                        ...current,
                        [section.key]: event.target.value,
                      }))
                    }
                    className="w-full resize-y rounded-lg border border-slate-300 bg-white px-3 py-3 text-sm leading-7 text-slate-900 outline-none focus:border-sky-600 focus:ring-2 focus:ring-sky-100"
                  />
                </div>
              ))}
            </div>
          </section>
          <section aria-labelledby="customer-images">
            <h3 id="customer-images" className="mb-3 text-lg font-bold">
              Customer screenshots
            </h3>
            {imageBusy && (
              <p role="status" className="mb-2 text-xs text-sky-800">
                Loading images...
              </p>
            )}
            {gallery("customer")}
            <button
              type="button"
              className="mt-2 text-xs font-medium text-sky-800 underline"
              disabled={imageBusy || busy}
              onClick={async () => {
                setImageBusy(true);
                try {
                  const data = await api.importCustomerScreenshots(ticket.id);
                  setImages((current) =>
                    mergeScreenshots(current, data?.results),
                  );
                  setNote(
                    data.import_failed
                      ? "Some images could not be imported."
                      : "",
                  );
                } catch {
                  setError("Customer screenshots could not be loaded.");
                } finally {
                  setImageBusy(false);
                }
              }}
            >
              Reload customer screenshots
            </button>
          </section>
          <section aria-labelledby="support-images">
            <h3 id="support-images" className="mb-3 text-lg font-bold">
              Support screenshots
            </h3>
            {gallery("support")}
            <input
              ref={fileInput}
              type="file"
              accept="image/png,image/jpeg,image/webp"
              multiple
              className="hidden"
              aria-label="Add support screenshots"
              disabled={imageBusy || busy}
              onChange={upload}
            />
            <button
              ref={uploadButton}
              type="button"
              className="btn-secondary mt-3"
              disabled={imageBusy || busy}
              onClick={() => fileInput.current?.click()}
            >
              Add screenshots
            </button>
            <p className="mt-2 text-[11px] text-slate-500">
              PNG, JPEG or WebP | Up to 5 MB each. Uploaded images stay attached
              to this support ticket.
            </p>
          </section>
          <section aria-labelledby="referral-links">
            <h3 id="referral-links" className="mb-3 text-lg font-bold">
              Related URLs
            </h3>
            <div className="space-y-2">
              {urls.map((url, index) => (
                <div key={index} className="flex gap-2">
                  <input
                    type="url"
                    aria-label={`Related URL ${index + 1}`}
                    placeholder="https://example.com/affected-page"
                    maxLength={2000}
                    value={url}
                    className="min-w-0 flex-1 rounded-lg border border-slate-300 bg-white px-3 py-2.5 text-sm"
                    disabled={busy}
                    onChange={(event) =>
                      setUrls((value) =>
                        value.map((item, i) =>
                          i === index ? event.target.value : item,
                        ),
                      )
                    }
                  />
                  <button
                    type="button"
                    aria-label={`Remove URL ${index + 1}`}
                    className="px-2 text-slate-500"
                    disabled={busy}
                    onClick={() =>
                      setUrls((value) => value.filter((_, i) => i !== index))
                    }
                  >
                    Remove
                  </button>
                </div>
              ))}
            </div>
            {urls.length < 10 && (
              <button
                type="button"
                className="mt-3 text-xs font-medium text-sky-800"
                onClick={() => setUrls((value) => [...value, ""])}
              >
                + Add another URL
              </button>
            )}
          </section>
          {note && (
            <p
              role="status"
              className="rounded-lg bg-sky-50 p-3 text-xs leading-6 text-sky-900"
            >
              {note}
            </p>
          )}
          {error && (
            <p
              role="alert"
              className="rounded-lg bg-red-50 p-3 text-sm text-red-800"
            >
              {error}
            </p>
          )}
        </div>
        <footer className="flex shrink-0 items-center justify-between gap-3 border-t border-slate-200 bg-white px-5 py-4 sm:px-7">
          <span className="hidden text-xs text-slate-500 sm:block">
            Customer details, issue, images and links will be available to
            engineering.
          </span>
          <div className="ms-auto flex gap-2">
            <button
              type="button"
              className="btn-secondary"
              disabled={busy || generating || imageBusy}
              onClick={close}
            >
              Cancel
            </button>
            <button
              className="btn-primary"
              disabled={
                busy ||
                generating ||
                imageBusy ||
                !sections.issue_description.trim()
              }
            >
              {busy ? "Sending..." : "Send to engineering"}
            </button>
          </div>
        </footer>
      </form>
    </dialog>
  );
}

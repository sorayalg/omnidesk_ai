import { useSessionDraft } from "../hooks/useSessionDraft";
import { draftKey } from "../drafts";
import { useEffect, useId, useRef, useState } from "react";
import { dateTimeText } from "./ui";

function Composer({
  api,
  ticketId,
  account,
  members,
  comment,
  onSaved,
  onCancel,
}) {
  const [body, setBody, clearBody] = useSessionDraft(
    draftKey(
      account,
      comment ? `comment-edit-${comment.id}` : "comment-new",
      ticketId,
    ),
    comment?.body || "",
  );
  const [mentions, setMentions, clearMentions] = useSessionDraft(
    draftKey(
      account,
      comment ? `mentions-edit-${comment.id}` : "mentions-new",
      ticketId,
    ),
    comment?.mentions || [],
  );
  const [files, setFiles] = useState([]),
    [keep, setKeep] = useState(comment?.images || []);
  const [busy, setBusy] = useState(false),
    [error, setError] = useState(""),
    [suggest, setSuggest] = useState(false),
    [query, setQuery] = useState(""),
    [choice, setChoice] = useState(0);
  const textarea = useRef(null),
    fileInput = useRef(null),
    requestId = useRef(crypto.randomUUID()),
    mentionStart = useRef(null);
  const lastPayload = useRef(null);
  const listId = useId();
  const matches = members
    .filter((member) => member.name.toLowerCase().includes(query.toLowerCase()))
    .slice(0, 8);
  function typed(event) {
    const value = event.target.value;
    setBody(value);
    const caret = event.target.selectionStart;
    const prefix = value.slice(0, caret);
    const match = prefix.match(/(?:^|\s)@([^@\n]{0,50})$/);
    if (match) {
      mentionStart.current = caret - match[1].length - 1;
      setQuery(match[1]);
      setSuggest(true);
      setChoice(0);
    } else {
      setSuggest(false);
      mentionStart.current = null;
    }
  }
  function mention(member) {
    const input = textarea.current;
    const start = mentionStart.current ?? body.length;
    const end =
      mentionStart.current === null ? body.length : input.selectionStart;
    const token = `@${member.name} `;
    setBody(body.slice(0, start) + token + body.slice(end));
    setMentions((value) =>
      value.some((item) => item.id === member.id) ? value : [...value, member],
    );
    setSuggest(false);
    requestAnimationFrame(() => {
      input.focus();
      input.setSelectionRange(start + token.length, start + token.length);
    });
  }
  function selectFiles(event) {
    const added = Array.from(event.target.files || []);
    event.target.value = "";
    if (
      files.length + keep.length + added.length > 5 ||
      added.some(
        (file) =>
          !["image/png", "image/jpeg", "image/webp"].includes(file.type),
      ) ||
      [...files, ...added].reduce((sum, file) => sum + file.size, 0) >
        5 * 1024 * 1024
    ) {
      setError("Use up to 5 PNG, JPEG or WebP images, totaling at most 5 MB.");
      return;
    }
    setFiles((value) => [...value, ...added]);
    setError("");
  }
  async function submit(event) {
    event.preventDefault();
    if (busy) return;
    setBusy(true);
    setError("");
    try {
      const images = [];
      for (const file of files) {
        const encoded = await new Promise((resolve, reject) => {
          const reader = new FileReader();
          reader.onload = () => resolve(String(reader.result).split(",")[1]);
          reader.onerror = reject;
          reader.readAsDataURL(file);
        });
        images.push({
          filename: file.name,
          mime_type: file.type,
          data: encoded,
        });
      }
      const payload = {
        body,
        mentions: mentions
          .filter((member) => body.includes(`@${member.name}`))
          .map((member) => member.id),
        images,
      };
      const signature = JSON.stringify(payload);
      if (lastPayload.current !== signature) {
        requestId.current = crypto.randomUUID();
        lastPayload.current = signature;
      }
      const saved = comment
        ? await api.editEngineeringComment(comment.id, {
            ...payload,
            keep_images: keep.map((image) => image.id),
            expected_version: comment.version,
          })
        : await api.createEngineeringComment(ticketId, {
            ...payload,
            request_id: requestId.current,
          });
      clearBody();
      clearMentions();
      setFiles([]);
      requestId.current = crypto.randomUUID();
      lastPayload.current = null;
      onSaved(saved);
    } catch (err) {
      setError(
        err.code === "comment_conflict"
          ? "This comment changed in another session. Cancel editing, then open the latest version. Your draft is still here."
          : "Could not save the comment. Your draft is preserved.",
      );
    } finally {
      setBusy(false);
    }
  }
  return (
    <form
      onSubmit={submit}
      className="space-y-3 rounded-xl border border-slate-200 bg-white p-4"
    >
      <label
        className="block text-sm font-semibold text-slate-800"
        htmlFor={listId}
      >
        {comment ? "Edit comment" : "Add an internal comment"}
      </label>
      <div className="relative">
        <textarea
          id={listId}
          ref={textarea}
          aria-label={comment ? "Edit comment" : "Comment text"}
          aria-expanded={suggest}
          aria-controls={suggest ? `${listId}-members` : undefined}
          aria-activedescendant={
            suggest && matches[choice]
              ? `${listId}-${matches[choice].id}`
              : undefined
          }
          rows={4}
          maxLength={20000}
          disabled={busy}
          value={body}
          onChange={typed}
          onKeyDown={(event) => {
            if (!suggest) return;
            if (event.key === "ArrowDown") {
              event.preventDefault();
              setChoice((value) => (value + 1) % Math.max(1, matches.length));
            } else if (event.key === "ArrowUp") {
              event.preventDefault();
              setChoice(
                (value) =>
                  (value - 1 + matches.length) % Math.max(1, matches.length),
              );
            } else if (event.key === "Enter" && matches[choice]) {
              event.preventDefault();
              mention(matches[choice]);
            } else if (event.key === "Escape") {
              event.preventDefault();
              event.stopPropagation();
              setSuggest(false);
            }
          }}
          placeholder="Share an update or type @ to mention a teammate..."
          className="w-full rounded-lg border border-slate-300 bg-white p-3 text-sm leading-7 text-slate-900 outline-none focus:border-sky-500 focus:ring-2 focus:ring-sky-100"
        />
        {suggest && (
          <div className="mt-2 rounded-lg border border-slate-200 bg-white p-2 shadow-lg">
            <input
              aria-label="Search teammates to mention"
              className="mb-2 w-full rounded border border-slate-200 p-2 text-xs"
              value={query}
              onChange={(event) => {
                setQuery(event.target.value);
                setChoice(0);
              }}
            />
            <ul
              id={`${listId}-members`}
              role="listbox"
              aria-label="Mention a teammate"
            >
              {matches.map((member, index) => (
                <li
                  role="option"
                  aria-selected={choice === index}
                  id={`${listId}-${member.id}`}
                  key={member.id}
                >
                  <button
                    type="button"
                    className={`w-full rounded px-3 py-2 text-start text-sm ${choice === index ? "bg-sky-50 text-sky-900" : "text-slate-700"}`}
                    onMouseDown={(event) => event.preventDefault()}
                    onClick={() => mention(member)}
                  >
                    {member.name}
                  </button>
                </li>
              ))}
            </ul>
            {!matches.length && (
              <p className="p-2 text-xs text-slate-500">No teammates found.</p>
            )}
          </div>
        )}
      </div>
      {mentions.length > 0 && (
        <p className="text-xs text-sky-800">
          Mentioned:{" "}
          {mentions
            .filter((member) => body.includes(`@${member.name}`))
            .map((member) => member.name)
            .join(", ")}
        </p>
      )}
      {(files.length > 0 || keep.length > 0) && (
        <ul className="space-y-2">
          {keep.map((image) => (
            <li
              key={image.id}
              className="flex items-center justify-between rounded bg-slate-50 px-3 py-2 text-xs"
            >
              <span className="truncate">{image.filename}</span>
              <button
                type="button"
                disabled={busy}
                aria-label={`Remove ${image.filename}`}
                onClick={() =>
                  setKeep((value) =>
                    value.filter((item) => item.id !== image.id),
                  )
                }
              >
                Remove
              </button>
            </li>
          ))}
          {files.map((file, index) => (
            <li
              key={index}
              className="flex items-center justify-between rounded bg-slate-50 px-3 py-2 text-xs"
            >
              <span className="truncate">{file.name}</span>
              <button
                type="button"
                disabled={busy}
                aria-label={`Remove ${file.name}`}
                onClick={() =>
                  setFiles((value) => value.filter((_, i) => i !== index))
                }
              >
                Remove
              </button>
            </li>
          ))}
        </ul>
      )}
      {error && (
        <p role="alert" className="text-xs leading-6 text-red-800">
          {error}
        </p>
      )}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex gap-2">
          <button
            type="button"
            className="btn-secondary"
            disabled={busy}
            onClick={() => {
              mentionStart.current = null;
              setQuery("");
              setChoice(0);
              setSuggest((value) => !value);
            }}
          >
            @ Mention
          </button>
          <button
            type="button"
            className="btn-secondary"
            disabled={busy}
            onClick={() => fileInput.current.click()}
          >
            Add image
          </button>
          <input
            ref={fileInput}
            type="file"
            className="hidden"
            aria-label="Comment images"
            accept="image/png,image/jpeg,image/webp"
            multiple
            disabled={busy}
            onChange={selectFiles}
          />
        </div>
        <div className="flex gap-2">
          {comment && (
            <button
              type="button"
              className="btn-secondary"
              disabled={busy}
              onClick={onCancel}
            >
              Cancel edit
            </button>
          )}
          <button
            className="btn-primary"
            disabled={busy || (!body.trim() && !files.length && !keep.length)}
          >
            {busy ? "Saving..." : comment ? "Save comment" : "Post comment"}
          </button>
        </div>
      </div>
      <p className="text-[11px] leading-5 text-slate-500">
        Text drafts are kept in this browser tab; reselect unsent images after
        reopening. Mentioned teammates receive an in-app notification. Images:
        maximum 5 MB total.
      </p>
    </form>
  );
}

export default function EngineeringComments({ api, ticketId, account }) {
  const [comments, setComments] = useState([]),
    [members, setMembers] = useState([]),
    [older, setOlder] = useState(null),
    [editing, setEditing] = useState(null),
    [error, setError] = useState(""),
    [loading, setLoading] = useState(true),
    [olderBusy, setOlderBusy] = useState(false);
  const cursorInitialized = useRef(false);
  function merge(rows) {
    setComments((current) =>
      Array.from(
        new Map([...current, ...rows].map((row) => [row.id, row])).values(),
      ).sort((a, b) => a.id - b.id),
    );
  }
  useEffect(() => {
    const controller = new AbortController();
    let timer;
    async function load() {
      try {
        const data = await api.engineeringComments(
          ticketId,
          null,
          controller.signal,
        );
        if (!controller.signal.aborted) {
          merge(data.results);
          setMembers(data.members);
          setOlder((value) => (value === null ? data.older_before : value));
          setError("");
        }
      } catch {
        if (!controller.signal.aborted)
          setError("Comments could not be loaded.");
      } finally {
        if (!controller.signal.aborted) {
          setLoading(false);
          timer = setTimeout(load, 15000);
        }
      }
    }
    load();
    return () => {
      controller.abort();
      clearTimeout(timer);
    };
  }, [api, ticketId]);
  async function loadOlder() {
    if (!older || olderBusy) return;
    setOlderBusy(true);
    try {
      const data = await api.engineeringComments(ticketId, older);
      merge(data.results);
      setOlder(data.older_before);
    } catch {
      setError("Older comments could not be loaded.");
    } finally {
      setOlderBusy(false);
    }
  }
  return (
    <section
      aria-label="Engineering comments"
      className="space-y-4 border-t border-slate-200 bg-slate-50/70 p-4 sm:p-5"
    >
      <header>
        <h3 className="text-lg font-semibold text-slate-900">Comments</h3>
        <p className="mt-1 text-xs text-slate-600">
          Discuss this investigation with support and engineering.
        </p>
      </header>
      {error && (
        <p role="alert" className="text-xs text-red-800">
          {error}
        </p>
      )}
      {loading && (
        <p role="status" className="text-sm text-slate-500">
          Loading comments...
        </p>
      )}
      {older && (
        <button
          className="btn-secondary"
          disabled={olderBusy}
          onClick={loadOlder}
        >
          Load older comments
        </button>
      )}
      <ol className="space-y-3">
        {comments.map((comment) => (
          <li key={comment.id}>
            {editing?.id === comment.id ? (
              <Composer
                key={`edit-${comment.id}`}
                api={api}
                ticketId={ticketId}
                account={account}
                members={members}
                comment={editing}
                onCancel={() => setEditing(null)}
                onSaved={(saved) => {
                  merge([saved]);
                  setEditing(null);
                }}
              />
            ) : (
              <article className="rounded-xl border border-slate-200 bg-white p-4">
                <header className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="grid size-8 place-items-center rounded-full bg-slate-100 text-xs font-semibold text-slate-600">
                      {comment.author.name.slice(0, 1).toUpperCase()}
                    </span>
                    <strong className="text-sm font-semibold text-slate-800">
                      {comment.author.name}
                    </strong>
                    <time className="text-[11px] text-slate-500">
                      {dateTimeText(comment.created_at)}
                      {comment.edited_at ? " ? Edited" : ""}
                    </time>
                  </div>
                  {comment.can_edit && (
                    <button
                      type="button"
                      className="text-xs font-medium text-sky-800 hover:underline"
                      onClick={() => setEditing(comment)}
                    >
                      Edit comment
                    </button>
                  )}
                </header>
                <p className="whitespace-pre-wrap text-sm leading-7 text-slate-900 wrap-anywhere">
                  {comment.body}
                </p>
                {comment.mentions.length > 0 && (
                  <div className="mt-3 flex flex-wrap gap-1">
                    {comment.mentions.map((member) => (
                      <span
                        key={member.id}
                        className="rounded bg-sky-50 px-2 py-1 text-[11px] font-medium text-sky-900"
                      >
                        @{member.name}
                      </span>
                    ))}
                  </div>
                )}
                {comment.images.length > 0 && (
                  <div className="mt-3 grid grid-cols-2 gap-3 sm:grid-cols-3">
                    {comment.images.map((image) => (
                      <a
                        key={image.id}
                        href={image.url}
                        target="_blank"
                        rel="noreferrer"
                        className="overflow-hidden rounded-lg border border-slate-200"
                      >
                        <img
                          src={image.url}
                          alt={image.filename}
                          loading="lazy"
                          className="h-28 w-full bg-slate-50 object-contain"
                        />
                        <span className="block truncate p-2 text-xs text-slate-600">
                          {image.filename}
                        </span>
                      </a>
                    ))}
                  </div>
                )}
              </article>
            )}
          </li>
        ))}
      </ol>
      {!loading && !comments.length && (
        <p className="rounded-lg border border-dashed border-slate-300 p-5 text-sm text-slate-500">
          No comments yet. Start the discussion below.
        </p>
      )}
      <Composer
        api={api}
        ticketId={ticketId}
        account={account}
        members={members}
        onSaved={(saved) => merge([saved])}
      />
    </section>
  );
}

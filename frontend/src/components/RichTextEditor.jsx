import { useEffect } from "react";
import { useEditor, EditorContent, useEditorState } from "@tiptap/react";
import StarterKit from "@tiptap/starter-kit";
import { TextStyleKit } from "@tiptap/extension-text-style";

export function plainDocument(text = "") {
  return {
    type: "doc",
    content: text
      .split("\n")
      .map((line) => ({
        type: "paragraph",
        ...(line ? { content: [{ type: "text", text: line }] } : {}),
      })),
  };
}
export default function RichTextEditor({
  label,
  initialDoc,
  initialText,
  disabled,
  onChange,
  compact = false,
}) {
  const editor = useEditor({
    extensions: [
      StarterKit.configure({ link: false, heading: { levels: [1, 2, 3] } }),
      TextStyleKit.configure({ backgroundColor: false, lineHeight: false }),
    ],
    content: initialDoc?.type ? initialDoc : plainDocument(initialText),
    editable: !disabled,
    editorProps: {
      attributes: {
        role: "textbox",
        "aria-label": label,
        "aria-multiline": "true",
        dir: "auto",
        class: `rich-document ${compact ? "min-h-48" : "min-h-72"} p-5 sm:p-7 outline-none`,
      },
    },
    onUpdate: ({ editor }) =>
      onChange?.({ doc: editor.getJSON(), text: editor.getText() }),
  });
  useEffect(() => {
    editor?.setEditable(!disabled);
  }, [editor, disabled]);
  const state = useEditorState({
    editor,
    selector: ({ editor }) =>
      editor
        ? {
            bold: editor.isActive("bold"),
            italic: editor.isActive("italic"),
            underline: editor.isActive("underline"),
            bullet: editor.isActive("bulletList"),
            ordered: editor.isActive("orderedList"),
            font: editor.getAttributes("textStyle").fontFamily || "Segoe UI",
            size: editor.getAttributes("textStyle").fontSize || "16px",
            color: editor.getAttributes("textStyle").color || "#0f172a",
          }
        : null,
  });
  function button(title, text, run, active = false) {
    return (
      <button
        key={title}
        title={title}
        aria-label={title}
        aria-pressed={active}
        type="button"
        disabled={disabled}
        onMouseDown={(event) => event.preventDefault()}
        onClick={run}
        className={`grid h-8 min-w-8 place-items-center rounded px-2 text-sm transition disabled:opacity-40 ${active ? "bg-sky-100 text-sky-900" : "text-slate-700 hover:bg-slate-200"}`}
      >
        {text}
      </button>
    );
  }
  if (!editor) return null;
  return (
    <div
      className={`overflow-hidden rounded-lg border ${disabled ? "border-slate-200" : "border-slate-300 focus-within:border-sky-500 focus-within:ring-2 focus-within:ring-sky-100"} bg-white`}
    >
      {!disabled && (
        <div
          role="toolbar"
          aria-label={`${label} formatting`}
          className="flex flex-wrap items-center gap-1 border-b border-slate-200 bg-slate-50 px-3 py-2"
        >
          <select
            aria-label={`${label} font`}
            className="h-8 max-w-32 rounded border border-slate-200 bg-white px-2 text-xs"
            value={state?.font}
            onChange={(e) =>
              editor.chain().focus().setFontFamily(e.target.value).run()
            }
          >
            {["Segoe UI", "Arial", "Georgia", "Verdana", "monospace"].map(
              (font) => (
                <option key={font}>{font}</option>
              ),
            )}
          </select>
          <select
            aria-label={`${label} font size`}
            className="h-8 rounded border border-slate-200 bg-white px-1 text-xs"
            value={state?.size}
            onChange={(e) =>
              editor.chain().focus().setFontSize(e.target.value).run()
            }
          >
            {[12, 14, 16, 18, 24].map((size) => (
              <option key={size} value={`${size}px`}>
                {size}
              </option>
            ))}
          </select>
          <span className="mx-1 h-5 border-s border-slate-300" />
          {button(
            "Bold",
            "B",
            () => editor.chain().focus().toggleBold().run(),
            state?.bold,
          )}
          {button(
            "Italic",
            <i>I</i>,
            () => editor.chain().focus().toggleItalic().run(),
            state?.italic,
          )}
          {button(
            "Underline",
            <u>U</u>,
            () => editor.chain().focus().toggleUnderline().run(),
            state?.underline,
          )}
          <select
            aria-label={`${label} text color`}
            className="h-8 max-w-24 rounded border border-slate-200 bg-white px-1 text-xs"
            value={state?.color}
            onChange={(e) =>
              editor.chain().focus().setColor(e.target.value).run()
            }
          >
            {[
              ["#0f172a", "Ink"],
              ["#1e40af", "Blue"],
              ["#166534", "Green"],
              ["#991b1b", "Red"],
              ["#6b21a8", "Purple"],
              ["#92400e", "Brown"],
            ].map(([color, name]) => (
              <option key={color} value={color}>
                {name}
              </option>
            ))}
          </select>
          <span className="mx-1 h-5 border-s border-slate-300" />
          {button(
            "Bullet list",
            "? List",
            () => editor.chain().focus().toggleBulletList().run(),
            state?.bullet,
          )}
          {button(
            "Numbered list",
            "1. List",
            () => editor.chain().focus().toggleOrderedList().run(),
            state?.ordered,
          )}
          {button("Heading", "H2", () =>
            editor.chain().focus().toggleHeading({ level: 2 }).run(),
          )}
          {button("Code block", "</>", () =>
            editor.chain().focus().toggleCodeBlock().run(),
          )}
          {button("Clear formatting", "Tx", () =>
            editor.chain().focus().unsetAllMarks().clearNodes().run(),
          )}
          {button("Undo", "?", () => editor.chain().focus().undo().run())}
          {button("Redo", "?", () => editor.chain().focus().redo().run())}
        </div>
      )}
      <EditorContent editor={editor} />
      {!disabled && (
        <div className="border-t border-slate-100 px-4 py-2 text-[11px] text-slate-500">
          Select text to format ? Ctrl+B bold ? Ctrl+I italic ? Ctrl+Z undo
        </div>
      )}
    </div>
  );
}

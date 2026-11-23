from rest_framework.exceptions import ValidationError

NODES = {"doc", "paragraph", "text", "heading", "bulletList", "orderedList", "listItem", "blockquote", "codeBlock", "hardBreak", "horizontalRule"}
COLORS = {"#0f172a", "#1e40af", "#166534", "#991b1b", "#6b21a8", "#92400e"}
FONTS = {"Arial", "Georgia", "Verdana", "monospace", "Segoe UI"}


def clean_document(value):
    count = 0
    def clean(node, depth=0):
        nonlocal count
        count += 1
        if depth > 20 or count > 3000 or not isinstance(node, dict) or node.get("type") not in NODES:
            raise ValidationError("Invalid rich text document.")
        kind = node["type"]
        result = {"type": kind}
        attrs = node.get("attrs") or {}
        if not isinstance(attrs, dict):
            raise ValidationError("Invalid attributes.")
        if kind == "heading":
            level = attrs.get("level", 2)
            if level not in (1, 2, 3): raise ValidationError("Invalid heading.")
            result["attrs"] = {"level": level}
        if kind == "orderedList":
            result["attrs"] = {"start": 1}
        if kind == "text":
            text = node.get("text")
            if not isinstance(text, str): raise ValidationError("Invalid text.")
            result["text"] = text
            marks = []
            for mark in node.get("marks", []):
                if not isinstance(mark, dict): raise ValidationError("Invalid formatting.")
                name = mark.get("type")
                if name in ("bold", "italic", "underline", "strike", "code"):
                    marks.append({"type": name})
                elif name == "textStyle":
                    style = mark.get("attrs") or {}
                    if not isinstance(style, dict): raise ValidationError("Invalid style.")
                    allowed = {}
                    for key, values in [("color", COLORS), ("fontFamily", FONTS), ("fontSize", {"12px", "14px", "16px", "18px", "24px"})]:
                        if style.get(key) in values: allowed[key] = style[key]
                    if allowed: marks.append({"type": name, "attrs": allowed})
                else: raise ValidationError("Unsupported formatting.")
            if marks: result["marks"] = marks
        content = node.get("content", [])
        if not isinstance(content, list): raise ValidationError("Invalid content.")
        if content: result["content"] = [clean(child, depth+1) for child in content]
        return result
    doc = clean(value)
    if doc["type"] != "doc": raise ValidationError("Invalid document root.")
    def plain(node):
        if node["type"] == "text": return node["text"]
        if node["type"] == "hardBreak": return "\n"
        return "".join(plain(child) for child in node.get("content", [])) + ("\n" if node["type"] in ("paragraph", "heading", "codeBlock") else "")
    text = plain(doc).strip()
    if len(text) > 20000: raise ValidationError("Text exceeds 20000 characters.")
    return doc, text

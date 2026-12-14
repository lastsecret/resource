export function formatJson(source: string): string | null {
  try {
    JSON.parse(source);
  } catch {
    return null;
  }

  // Use the parsed value only to validate syntax. Keep the original tokens so
  // large numbers, escapes and duplicate keys display exactly as received.
  const tokens = source.match(/"(?:\\[\s\S]|[^"\\])*"|[{},:[\]]|[^\s"{}[\],:]+/g) ?? [];
  const output: string[] = [];
  let depth = 0;
  const lineBreak = () => "\n" + "  ".repeat(depth);
  for (let i = 0; i < tokens.length; i++) {
    const token = tokens[i];
    if (token === "{" || token === "[") {
      const close = token === "{" ? "}" : "]";
      if (tokens[i + 1] === close) {
        output.push(token, close);
        i++;
      } else {
        depth++;
        if (depth > 80) return null;
        output.push(token, lineBreak());
      }
    } else if (token === "}" || token === "]") {
      depth--;
      output.push(lineBreak(), token);
    } else if (token === ",") {
      output.push(token, lineBreak());
    } else if (token === ":") {
      output.push(": ");
    } else {
      output.push(token);
    }
  }
  return output.join("");
}

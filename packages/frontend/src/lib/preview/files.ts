export type Kind = 'markdown' | 'table' | 'diagram' | 'picture' | 'pdf';

const KINDS: Record<string, Kind> = {
  md: 'markdown', markdown: 'markdown', mdx: 'markdown', csv: 'table', tsv: 'table', mmd: 'diagram', mermaid: 'diagram',
  png: 'picture', jpg: 'picture', jpeg: 'picture', gif: 'picture', webp: 'picture', bmp: 'picture', svg: 'picture', pdf: 'pdf',
};

/** How a file is shown drawn, or null when it is text only. */
export const kindOf = (path: string): Kind | null => KINDS[path.split('.').pop()?.toLowerCase() ?? ''] ?? null;

/** Files that are no text, so there is nothing to edit. */
export const isNoText = (path: string): boolean => /\.(png|jpe?g|gif|webp|bmp|pdf)$/i.test(path);

/** The file a link in a document points to, or null when it points out of the folder or to the web. */
export function linkedFile(from: string, link: string): string | null {
  if (/^[a-z][a-z0-9+.-]*:|^\/\/|^#/i.test(link)) return null;
  let target = link.split(/[?#]/)[0];
  try {
    target = decodeURIComponent(target);
  } catch {
    return null;
  }
  const parts = target.startsWith('/') ? [] : from.split(/[/\\]/).slice(0, -1);
  for (const part of target.split(/[/\\]/)) {
    if (part === '..') {
      if (parts.pop() === undefined) return null;
    } else if (part && part !== '.') parts.push(part);
  }
  return parts.join('/') || null;
}

/** The rows of a table in text. A field in quotes can hold the separator, quotes and line breaks. */
export function readTable(text: string, separator: string): string[][] {
  const rows: string[][] = [];
  let row: string[] = [];
  let field = '';
  let quoted = false;
  for (let index = 0; index < text.length; index += 1) {
    const letter = text[index];
    if (quoted) {
      if (letter !== '"') field += letter;
      else if (text[index + 1] === '"') { field += '"'; index += 1; } else quoted = false;
    } else if (letter === '"' && !field) quoted = true;
    else if (letter === separator) { row.push(field); field = ''; } else if (letter === '\n') {
      rows.push([...row, field.replace(/\r$/, '')]);
      row = [];
      field = '';
    } else field += letter;
  }
  if (field || row.length) rows.push([...row, field]);
  return rows.filter((cells) => cells.some(Boolean));
}

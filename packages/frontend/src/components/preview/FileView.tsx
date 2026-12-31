'use client';

import { memo, useDeferredValue, useMemo, useState } from 'react';
import { Columns2, Eye, FileCode2 } from 'lucide-react';
import { clsx } from 'clsx';
import { MonacoEditor } from '@/components/editor/MonacoEditor';
import { IconButton } from '@/components/shell/Shell';
import { filesApi } from '@/lib/api/client';
import { isNoText, kindOf, readTable, type Kind } from '@/lib/preview/files';
import { usePreferencesStore, type FileView as View } from '@/lib/stores/preferencesStore';
import { DiagramText } from './DiagramView';
import { MarkdownText } from './MarkdownText';

const MOST_ROWS = 1000;
const VIEWS: Array<{ name: View; label: string; Icon: typeof Eye }> = [
  { name: 'text', label: 'Text', Icon: FileCode2 },
  { name: 'both', label: 'Side by side', Icon: Columns2 },
  { name: 'preview', label: 'Preview', Icon: Eye },
];

interface FileViewProps {
  path: string;
  workspace: string;
  version: number;
  content: string;
  readOnly: boolean;
  onDirtyChange: (dirty: boolean) => void;
  onMetaChange: (meta: { eol: 'LF' | 'CRLF' }) => void;
  onOpenFile: (path: string) => void;
}

/** An open file: its text, how it looks, or both beside each other. */
export function FileView({ path, workspace, version, content, readOnly, onDirtyChange, onMetaChange, onOpenFile }: FileViewProps) {
  const kind = kindOf(path);
  const { fileView, setFileView } = usePreferencesStore();
  const [text, setText] = useState(content);
  // Drawing must not slow the typing down.
  const drawn = useDeferredValue(text);
  if (kind && isNoText(path)) {
    return <div className="flex h-full flex-col"><Bar path={path} /><AsItIs kind={kind} path={path} workspace={workspace} version={version} /></div>;
  }
  const view = kind ? fileView : 'text';
  const views = kind && VIEWS.map(({ name, label, Icon }) => (
    <IconButton key={name} label={label} active={view === name} onClick={() => setFileView(name)}><Icon size={14} /></IconButton>
  ));
  return (
    <div className="flex h-full flex-col">
      {view === 'preview' && <Bar path={path}>{views}</Bar>}
      <div className="flex min-h-0 flex-1">
        <div className={clsx('min-w-0 flex-1', view === 'preview' && 'hidden')}>
          <MonacoEditor
            filePath={path}
            workspace={workspace}
            version={version}
            initialContent={content}
            readOnly={readOnly}
            onText={setText}
            onDirtyChange={onDirtyChange}
            onMetaChange={onMetaChange}
            actions={views}
          />
        </div>
        {kind && view !== 'text' && (
          <div className={clsx('min-w-0 flex-1 overflow-auto', view === 'both' && 'border-l border-surface-overlay')}>
            <Drawn kind={kind} text={drawn} path={path} workspace={workspace} onOpenFile={onOpenFile} />
          </div>
        )}
      </div>
    </div>
  );
}

function Bar({ path, children }: { path: string; children?: React.ReactNode }) {
  return (
    <div className="flex h-10 flex-shrink-0 items-center justify-between border-b border-surface-overlay bg-surface-raised px-3">
      <span className="truncate font-mono text-xs text-gray-400">{path}</span>
      <span className="flex">{children}</span>
    </div>
  );
}

const Drawn = memo(function Drawn({ kind, text, path, workspace, onOpenFile }: {
  kind: Kind; text: string; path: string; workspace: string; onOpenFile: (path: string) => void;
}) {
  if (kind === 'table') return <Table text={text} separator={/\.tsv$/i.test(path) ? '\t' : ','} />;
  if (kind === 'diagram') return <div className="p-6"><DiagramText text={text} /></div>;
  if (kind === 'picture') return <div className="p-6"><img src={`data:image/svg+xml,${encodeURIComponent(text)}`} alt={path} className="mx-auto max-w-full" /></div>;
  return (
    <article className="chat-text mx-auto max-w-3xl px-6 py-8 text-gray-100">
      <MarkdownText text={text.replace(/^---\r?\n[\s\S]*?\r?\n---\r?\n/, '')} place={{ path, workspace, onOpenFile }} />
    </article>
  );
});

function AsItIs({ kind, path, workspace, version }: { kind: Kind; path: string; workspace: string; version: number }) {
  const address = `${filesApi.rawUrl(path, workspace)}&v=${version}`;
  if (kind === 'pdf') return <iframe src={address} title={path} className="min-h-0 w-full flex-1" />;
  return <div className="min-h-0 flex-1 overflow-auto p-6"><img src={address} alt={path} className="mx-auto max-w-full" /></div>;
}

function Table({ text, separator }: { text: string; separator: string }) {
  const [head = [], ...rows] = useMemo(() => readTable(text, separator), [text, separator]);
  const number = (cell: string) => cell !== '' && Number.isFinite(Number(cell));
  const right = head.map((_, column) => rows.length > 0 && rows.every((row) => !row[column] || number(row[column])));
  return (
    <div className="p-6">
      <table className="border-collapse text-sm">
        <thead>
          <tr>{head.map((cell, index) => <th key={index} className={clsx('sticky top-0 border-b border-surface-overlay bg-surface px-3 py-2 font-semibold text-gray-100', right[index] ? 'text-right' : 'text-left')}>{cell}</th>)}</tr>
        </thead>
        <tbody>
          {rows.slice(0, MOST_ROWS).map((row, at) => (
            <tr key={at} className="hover:bg-surface-raised">
              {row.map((cell, index) => <td key={index} className={clsx('border-b border-surface-overlay px-3 py-1.5 align-top text-gray-300', right[index] && 'text-right tabular-nums')}>{cell}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
      <p className="mt-3 text-xs text-gray-500">{rows.length > MOST_ROWS ? `The first ${MOST_ROWS} of ${rows.length} rows. The text has all of them.` : `${rows.length} rows`}</p>
    </div>
  );
}

'use client';

import { Children, isValidElement, type ReactNode } from 'react';
import ReactMarkdown, { type Components } from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { filesApi } from '@/lib/api/client';
import { linkedFile } from '@/lib/preview/files';
import { DiagramText } from './DiagramView';

/** Where a document stands, so that its links and pictures can be followed. */
export interface Place {
  path: string;
  workspace: string;
  onOpenFile: (path: string) => void;
}

const PLUGINS = [remarkGfm];

export function MarkdownText({ text, place }: { text: string; place?: Place }) {
  return <ReactMarkdown remarkPlugins={PLUGINS} components={place ? partsIn(place) : PARTS}>{text}</ReactMarkdown>;
}

const PARTS: Components = {
  pre: ({ children }) => {
    const code = Children.toArray(children)[0];
    if (isValidElement<{ className?: string; children?: ReactNode }>(code) && /\blanguage-mermaid\b/.test(code.props.className ?? '')) {
      return <div className="diagram"><DiagramText text={wordsOf(code.props.children)} /></div>;
    }
    return <pre>{children}</pre>;
  },
  // A picture from the web would tell its server what is read here, so it is only fetched on a click.
  img: ({ src, alt }) => <a href={src} target="_blank" rel="noreferrer">{alt || 'Picture on the web'}</a>,
  a: ({ href, children }) => <a href={href} target="_blank" rel="noreferrer">{children}</a>,
};

function partsIn({ path, workspace, onOpenFile }: Place): Components {
  const heading = (Tag: 'h1' | 'h2' | 'h3' | 'h4') =>
    function Heading({ children }: { children?: ReactNode }) {
      return <Tag id={anchor(wordsOf(children))}>{children}</Tag>;
    };
  return {
    ...PARTS,
    h1: heading('h1'), h2: heading('h2'), h3: heading('h3'), h4: heading('h4'),
    img: (props) => {
      const file = linkedFile(path, props.src ?? '');
      if (!file) return <a href={props.src} target="_blank" rel="noreferrer">{props.alt || 'Picture on the web'}</a>;
      return <img src={filesApi.rawUrl(file, workspace)} alt={props.alt ?? ''} />;
    },
    a: ({ href = '', children }) => {
      const file = linkedFile(path, href);
      if (file) return <a href={href} onClick={(e) => { e.preventDefault(); onOpenFile(file); }}>{children}</a>;
      if (href.startsWith('#')) {
        return <a href={href} onClick={(e) => { e.preventDefault(); document.getElementById(decodeURIComponent(href.slice(1)))?.scrollIntoView(); }}>{children}</a>;
      }
      return <a href={href} target="_blank" rel="noreferrer">{children}</a>;
    },
  };
}

function wordsOf(node: ReactNode): string {
  return Children.toArray(node).map((item) => (
    isValidElement<{ children?: ReactNode }>(item) ? wordsOf(item.props.children) : String(item)
  )).join('');
}

const anchor = (title: string) => title.toLowerCase().replace(/[^\p{L}\p{N}\s_-]/gu, '').trim().replace(/\s/g, '-');

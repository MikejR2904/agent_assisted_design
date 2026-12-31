'use client';

import { useEffect } from 'react';
import { X } from 'lucide-react';
import { clsx } from 'clsx';

/** The logo: the head of Nailong, or the whole figure. The pictures are made from pixels. */
export function Nailong({ whole = false, size }: { whole?: boolean; size: number }) {
  return (
    <img src={whole ? '/nailong.svg' : '/nailong-head.svg'} alt="" height={size} style={{ height: size, width: 'auto' }} className="flex-shrink-0" />
  );
}

export function IconButton({ label, active = false, onClick, children }: {
  label: string;
  active?: boolean;
  onClick: () => void;
  children: React.ReactNode;
}) {
  return (
    <button
      onClick={onClick}
      title={label}
      aria-label={label}
      aria-pressed={active}
      className={clsx(
        'flex h-8 w-8 flex-shrink-0 items-center justify-center rounded-lg transition-colors hover:bg-surface-elevated hover:text-gray-100',
        active ? 'bg-surface-elevated text-gray-100' : 'text-gray-500',
      )}
    >
      {children}
    </button>
  );
}

export interface Tab<Name extends string> {
  name: Name;
  label: string;
  /** Something in it is not saved. */
  mark?: boolean;
}

/** A few views side by side, of which one is shown. */
export function Tabs<Name extends string>({ tabs, shown, onShow, wide = false }: {
  tabs: Array<Tab<Name>>;
  shown: Name;
  onShow: (name: Name) => void;
  /** As wide as what is around it, instead of as wide as its words. */
  wide?: boolean;
}) {
  return (
    <div role="tablist" className={clsx('flex gap-4', !wide && 'flex-shrink-0')}>
      {tabs.map((tab) => (
        <button
          key={tab.name}
          role="tab"
          aria-selected={shown === tab.name}
          onClick={() => onShow(tab.name)}
          className={clsx(
            'flex items-center gap-1.5 whitespace-nowrap border-b-2 py-1 text-sm',
            shown === tab.name ? 'border-accent text-gray-100' : 'border-transparent text-gray-500 hover:text-gray-200',
          )}
        >
          {tab.label}
          {tab.mark && <span className="h-1.5 w-1.5 rounded-full bg-warning" title="Not saved" />}
        </button>
      ))}
    </div>
  );
}

/** A page that slides over the rest and goes away again. */
export function Drawer({ title, width, onClose, children }: {
  title: string;
  width: number;
  onClose: () => void;
  children: React.ReactNode;
}) {
  // On the window, because nothing in the page has to be focused.
  useEffect(() => {
    const close = (e: KeyboardEvent) => { if (e.key === 'Escape') onClose(); };
    window.addEventListener('keydown', close);
    return () => window.removeEventListener('keydown', close);
  }, [onClose]);
  return (
    <div className="fixed inset-0 z-40 flex">
      <div className="flex-1 bg-black/30" onClick={onClose} />
      <div role="dialog" aria-label={title} className="flex max-w-full flex-col border-l border-surface-overlay bg-surface shadow-float" style={{ width }}>
        <div className="flex items-center justify-between px-5 pb-2 pt-4">
          <h2 className="font-serif text-xl text-gray-100">{title}</h2>
          <IconButton label="Close" onClick={onClose}><X size={16} /></IconButton>
        </div>
        <div className="flex-1 overflow-hidden">{children}</div>
      </div>
    </div>
  );
}

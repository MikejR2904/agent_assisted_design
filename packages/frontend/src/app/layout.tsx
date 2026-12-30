import type { Metadata } from 'next';
import './globals.css';
import { Toaster } from 'react-hot-toast';
import { THEME_AT_START } from '@/lib/theme-start';

export const metadata: Metadata = {
  title: 'Nailong',
  description: 'Design chips together with an agent, from the specification to the layout',
};

const FONTS = 'https://fonts.googleapis.com/css2?family=JetBrains+Mono:wght@400;500;600'
  + '&family=Source+Sans+3:wght@400;500;600&family=Source+Serif+4:opsz,wght@8..60,400;8..60,600&display=swap';

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en" className="h-full" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_AT_START }} />
        <link rel="preconnect" href="https://fonts.googleapis.com" />
        <link href={FONTS} rel="stylesheet" />
      </head>
      <body className="h-full overflow-hidden bg-surface font-sans text-gray-100 antialiased" suppressHydrationWarning>
        {children}
        <Toaster position="bottom-right" toastOptions={{ className: 'text-sm' }} />
      </body>
    </html>
  );
}

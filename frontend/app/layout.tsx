import { readFileSync } from 'node:fs';
import { join } from 'node:path';
import { transpileModule } from 'typescript';
import type { Metadata } from 'next';
import { Oxanium, Source_Code_Pro } from 'next/font/google';
import './globals.css';
import { ClientLayout } from '@/components/layout/ClientLayout';
import { Toaster } from '@/components/ui/toaster';

const oxanium = Oxanium({ subsets: ['latin'], variable: '--font-oxanium' });
const sourceCodePro = Source_Code_Pro({ subsets: ['latin'], variable: '--font-scm' });

export const metadata: Metadata = {
  title: 'SovereignAI Edge',
  description: 'Portable Offline AI Platform',
  icons: { icon: '/sovereign.png' },
};

// Theme/font/language must apply before first paint — inline script, no jump.
// Reads localStorage cache; backend reconcile happens in bootTheme after load.
// NOTE: toString() serialization doesn't carry closures — every function
// bootTheme calls must be serialized alongside it.
// Next.js replaces 'use client' exports with server stubs during static prerender,
// so compile the raw sources to plain JS for this pre-paint inline script.
// ponytail: only API_BASE is needed from apiBase.ts — inline its resolution to
// keep the boot script free of imports/process.env (browser has neither).
const THEME_BOOT = `const API_BASE = globalThis.sovereignRuntime?.apiBase || 'http://127.0.0.1:8000';
${transpileModule(
  readFileSync(join(process.cwd(), 'lib/themeBoot.ts'), 'utf8').replace(
    /^import \{ API_BASE \} from '@\/lib\/apiBase';$/m,
    '',
  ),
  { compilerOptions: { target: 99 /* ESNext */, module: 99 /* ESNext */ } },
).outputText.replace(/^export /gm, '')}
bootTheme();`;

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="dark" suppressHydrationWarning>
      <head>
        <script dangerouslySetInnerHTML={{ __html: THEME_BOOT }} />
      </head>
      <body className={`${oxanium.variable} ${sourceCodePro.variable} font-sans`} suppressHydrationWarning>
        <ClientLayout>
          {children}
        </ClientLayout>
        <Toaster />
      </body>
    </html>
  );
}
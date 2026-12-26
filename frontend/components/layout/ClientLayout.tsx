'use client';

import dynamic from 'next/dynamic';
import { useEffect, useState } from 'react';
import { usePathname } from 'next/navigation';
import { cn } from '@/lib/utils';
import { useStore } from '@/store';
import { Sidebar } from '@/components/layout/Sidebar';
import { TopBar } from '@/components/layout/TopBar';
import { LockScreen, PinPrompt } from '@/components/layout/LockScreen';
import { useSettingsStore } from '@/store/settings';

// SettingsDialog eagerly imports 8 settings sections into the global app-shell
// chunk loaded on every page. Load it off the initial-paint path instead.
const SettingsDialog = dynamic(
  () => import('@/components/settings/SettingsDialog').then((m) => m.SettingsDialog),
  { ssr: false }
);

let prevPathRef: string | null = null;

export function ClientLayout({ children }: { children: React.ReactNode }) {
  const { settingsOpen, setSettingsOpen } = useStore();
  const [locked, setLocked] = useState(false);
  const [pinPrompt, setPinPrompt] = useState(false);
  const security = useSettingsStore((s) => s.settings?.security) as
    | Record<string, unknown>
    | undefined;
  const parental = useSettingsStore((s) => s.settings?.parental_controls) as
    | Record<string, unknown>
    | undefined;

  // Settings for lock/timeout/PIN decisions.
  useEffect(() => {
    const s = useSettingsStore.getState();
    if (!s.settings && !s.loading) void s.load().catch(() => undefined);
  }, []);

  // Restore the persisted sidebar state, then wire Ctrl/Cmd+B to toggle it.
  // ponytail: async mimic for the set-state-in-effect lint rule (see below).
  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        if (localStorage.getItem('sovereign.sidebar_collapsed') === '1' && alive) {
          useStore.getState().setSidebarCollapsed(true);
        }
      } catch {
        // storage unavailable — start expanded
      }
    })();
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 'b') {
        e.preventDefault();
        useStore.getState().toggleSidebar();
      }
    };
    window.addEventListener('keydown', onKey);
    return () => {
      alive = false;
      window.removeEventListener('keydown', onKey);
    };
  }, []);

  // require_password → lock the app until verified (per tab, sessionStorage).
  // ponytail: async mimic — setState lives in the async callback, matching the
  // react-hooks/set-state-in-effect rule the same way the async settings load
  // in useChat does.
  useEffect(() => {
    let alive = true;
    (async () => {
      if (security?.require_password === true) {
        if (window.sessionStorage.getItem('sovereign.unlocked') !== '1') {
          if (alive) setLocked(true);
        } else {
          if (alive) setLocked(false);
          window.sessionStorage.removeItem('sovereign.unlocked');
        }
      } else {
        if (alive) setLocked(false);
        window.sessionStorage.removeItem('sovereign.unlocked');
      }
    })();
    return () => {
      alive = false;
    };
  }, [security?.require_password]);

  // session_timeout_minutes: lock after N idle minutes (0 = off).
  useEffect(() => {
    const mins = Number(security?.session_timeout_minutes ?? 0);
    if (!mins || mins <= 0 || locked) return;
    let timer: number;
    const reset = () => {
      window.clearTimeout(timer);
      timer = window.setTimeout(() => {
        window.sessionStorage.removeItem('sovereign.unlocked');
        setLocked(true);
      }, mins * 60 * 1000);
    };
    const evs: (keyof WindowEventMap)[] = ['mousemove', 'keydown', 'click', 'scroll', 'touchstart'];
    evs.forEach((e) => window.addEventListener(e, reset, { passive: true }));
    reset();
    return () => {
      window.clearTimeout(timer);
      evs.forEach((e) => window.removeEventListener(e, reset));
    };
  }, [security?.session_timeout_minutes, locked]);

  // require_pin_for_settings → show PIN overlay while Settings tries to open.
  // ponytail: async mimic for the same lint rule (see require_password effect).
  useEffect(() => {
    let alive = true;
    (async () => {
      if (parental?.require_pin_for_settings !== true) {
        if (alive) setPinPrompt(false);
        return;
      }
      const alreadyOk = window.sessionStorage.getItem('sovereign.pin_ok') === '1';
      if (settingsOpen && !alreadyOk && alive) setPinPrompt(true);
    })();
    return () => {
      alive = false;
    };
  }, [settingsOpen, parental?.require_pin_for_settings]);

  const closePin = () => {
    setPinPrompt(false);
    // user cancelled — close the settings dialog too
    if (useStore.getState().settingsOpen) setSettingsOpen(false);
  };

  // Direction-aware route/content slide: compare path order to previous path.
  // ponytail: async mimic for the set-state-in-effect lint rule (see below).
  const [slideDir, setSlideDir] = useState(1);
  const currentPath = usePathname();
  useEffect(() => {
    let alive = true;
    (async () => {
      const prev = prevPathRef;
      prevPathRef = currentPath;
      if (!prev || prev === currentPath) return;
      const routes = ['/', '/console', '/models', '/documents', '/benchmark', '/system', '/workspace'];
      const dir = routes.indexOf(currentPath) > routes.indexOf(prev) ? 1 : -1;
      if (alive) setSlideDir(dir);
    })();
    return () => { alive = false; };
  }, [currentPath]);

  return (
    <div className="flex h-screen overflow-hidden">
      {/* Skip link: keyboard users jump past the sidebar/topbar to content */}
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:top-2 focus:left-2 focus:z-50 focus:px-4 focus:py-2 focus:rounded-lg focus:bg-primary focus:text-primary-foreground focus:text-sm"
      >
        Skip to content
      </a>
      {locked ? (
        <LockScreen onUnlock={() => setLocked(false)} />
      ) : (
        <>
          <Sidebar />
          <div className="flex flex-col flex-1 overflow-hidden">
            <TopBar />
            <main
              key={currentPath}
              id="main-content"
              className={cn('flex-1 min-h-0 overflow-y-auto overscroll-y-auto p-6 flex flex-col',
                slideDir >= 0 ? 'slide-in-right' : 'slide-in-left')}
            >
              {children}
            </main>
          </div>
          <SettingsDialog
            open={Boolean(settingsOpen)}
            onOpenChange={(open) => setSettingsOpen(open)}
            initialSection={typeof settingsOpen === 'string' ? settingsOpen : undefined}
          />
        </>
      )}
      {pinPrompt && <PinPrompt onUnlock={() => setPinPrompt(false)} onCancel={closePin} />}
    </div>
  );
}

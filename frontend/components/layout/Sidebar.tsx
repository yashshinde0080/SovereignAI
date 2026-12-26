'use client';

import Link from 'next/link';
import { usePathname } from 'next/navigation';
import { motion } from 'framer-motion';
import { cn } from '@/lib/utils';
import {
  MessageSquare,
  Box,
  Settings,
  Activity,
  FileText,
  Home,
  Gauge,
  Save
} from 'lucide-react';
import { useStore } from '@/store';
import { useReducedMotion } from '@/hooks/useReducedMotion';

const navItems = [
  { href: '/', icon: Home, label: 'Home' },
  { href: '/console', icon: MessageSquare, label: 'Console' },
  { href: '/models', icon: Box, label: 'Models' },
  { href: '/documents', icon: FileText, label: 'Documents' },
  { href: '/benchmark', icon: Gauge, label: 'Benchmark' },
  { href: '/system', icon: Activity, label: 'System' },
  { href: '/workspace', icon: Save, label: 'Workspace' },
];

export function Sidebar() {
  const pathname = usePathname();
  const { setSettingsOpen, sidebarCollapsed } = useStore();
  const reduce = useReducedMotion();

  return (
    <aside
      className={cn(
        'border-r bg-card flex flex-col shrink-0 overflow-hidden transition-[width] duration-200 ease-out',
        sidebarCollapsed ? 'w-16' : 'w-64'
      )}
    >
      {/* Logo — h-16 matches the TopBar so the bottom borders line up */}
      <div
        className={cn(
          'h-16 border-b flex items-center gap-3 shrink-0',
          sidebarCollapsed ? 'justify-center px-0' : 'px-4'
        )}
      >
        <img src="/sovereign.png" alt="SovereignAI" className="h-8 w-8 object-contain shrink-0" />
        {!sidebarCollapsed && (
          <div className="min-w-0">
            <h1 className="text-xl font-bold text-primary truncate">SovereignAI</h1>
            <p className="text-xs text-muted-foreground">Edge Platform</p>
          </div>
        )}
      </div>

      {/* Navigation */}
      <nav className={cn('flex-1 space-y-1 overflow-y-auto', sidebarCollapsed ? 'p-2' : 'p-4')}>
        {navItems.map((item) => {
          const isActive = pathname === item.href;
          return (
            <Link
              key={item.href}
              href={item.href}
              title={sidebarCollapsed ? item.label : undefined}
              aria-label={sidebarCollapsed ? item.label : undefined}
              aria-current={isActive ? 'page' : undefined}
              className={cn(
                'group relative flex items-center gap-3 rounded-lg text-sm transition-colors duration-150 active:scale-[0.98] motion-reduce:transform-none',
                sidebarCollapsed ? 'justify-center px-0 py-2' : 'px-3 py-2',
                isActive
                  ? 'text-primary-foreground dark:text-white'
                  : 'text-muted-foreground hover:text-foreground hover:bg-muted'
              )}
            >
              {isActive && (
                reduce ? (
                  <span className="absolute inset-0 rounded-lg bg-primary dark:bg-brand" />
                ) : (
                  <motion.span
                    layoutId="nav-active"
                    className="absolute inset-0 rounded-lg bg-primary dark:bg-brand"
                    transition={{ type: 'spring', stiffness: 420, damping: 34 }}
                  />
                )
              )}
              <item.icon className={cn("relative z-[1] h-4 w-4 shrink-0 transition-transform duration-200", isActive ? "scale-100" : "group-hover:scale-110 motion-reduce:transform-none")} />
              {!sidebarCollapsed && <span className="relative z-[1]">{item.label}</span>}
            </Link>
          );
        })}
      </nav>

      {/* Footer */}
      <div className={cn('border-t space-y-2 shrink-0', sidebarCollapsed ? 'p-2' : 'p-4')}>
        <button
          onClick={() => setSettingsOpen(true)}
          title={sidebarCollapsed ? 'Settings' : undefined}
          aria-label={sidebarCollapsed ? 'Settings' : undefined}
          className={cn(
            'group flex items-center gap-3 rounded-lg text-sm transition-all duration-150 active:scale-[0.98] motion-reduce:transform-none w-full text-muted-foreground hover:text-foreground hover:bg-muted',
            sidebarCollapsed ? 'justify-center px-0 py-2' : 'px-3 py-2'
          )}
        >
          <Settings className="h-4 w-4 shrink-0 transition-transform duration-300 group-hover:rotate-45 motion-reduce:transform-none" />
          {!sidebarCollapsed && 'Settings'}
        </button>
        <div className={cn('flex items-center', sidebarCollapsed ? 'justify-center' : 'justify-between px-3')}>
          {!sidebarCollapsed && (
            <p className="text-[10px] text-muted-foreground uppercase tracking-widest font-medium">SovereignAI</p>
          )}
          <p className="text-[10px] text-muted-foreground">v1.0.0</p>
        </div>
      </div>
    </aside>
  );
}
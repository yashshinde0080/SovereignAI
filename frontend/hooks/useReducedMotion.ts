'use client';

import { useSyncExternalStore } from 'react';

function subscribe(cb: () => void) {
  const mq = window.matchMedia('(prefers-reduced-motion: reduce)');
  mq.addEventListener('change', cb);
  return () => mq.removeEventListener('change', cb);
}
function get() { return window.matchMedia('(prefers-reduced-motion: reduce)').matches; }
function getServer() { return false; }

export function useReducedMotion() {
  return useSyncExternalStore(subscribe, get, getServer);
}

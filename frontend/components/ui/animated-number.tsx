'use client';

import { useEffect, useRef, useState } from 'react';
import { useReducedMotion } from '@/hooks/useReducedMotion';

/** GPU-free rAF counter: one frame loop per mounted numeric display, interruptible. */
export function AnimatedNumber({
  value,
  format,
  className,
}: {
  value: number;
  format?: (n: number) => string;
  className?: string;
}) {
  const reduce = useReducedMotion();
  const [display, setDisplay] = useState(value);
  const raf = useRef<number>(0);
  const fromRef = useRef(value);

  useEffect(() => {
    const to = Number.isFinite(value) ? value : 0;
    const from = fromRef.current;
    if (reduce || from === to) {
      fromRef.current = to;
      const id = requestAnimationFrame(() => setDisplay(to));
      return () => cancelAnimationFrame(id);
    }
    const start = performance.now();
    const dur = 420;
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / dur);
      const e = 1 - Math.pow(1 - t, 3); // easeOutCubic
      const v = from + (to - from) * e;
      fromRef.current = v;
      setDisplay(v);
      if (t < 1) raf.current = requestAnimationFrame(tick);
      else fromRef.current = to;
    };
    cancelAnimationFrame(raf.current);
    raf.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf.current);
  }, [value, reduce]);

  const text = format ? format(display) : String(Math.round(display));
  return <span className={className}>{text}</span>;
}

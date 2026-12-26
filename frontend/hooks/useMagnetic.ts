'use client';
import { useRef } from 'react';
import { useReducedMotion } from './useReducedMotion';

export function useMagnetic<T extends HTMLElement = HTMLButtonElement>(strength = 0.18) {
  const ref = useRef<T>(null);
  const reduce = useReducedMotion();
  const onMouseMove = (e: React.MouseEvent<T>) => {
    if (reduce || !ref.current) return;
    const r = ref.current.getBoundingClientRect();
    const x = (e.clientX - (r.left + r.width / 2)) * strength;
    const y = (e.clientY - (r.top + r.height / 2)) * strength;
    ref.current.style.transform = `translate(${x}px, ${y}px)`;
  };
  const onMouseLeave = () => { if (ref.current) ref.current.style.transform = ''; };
  return { ref, onMouseMove, onMouseLeave };
}

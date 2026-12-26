export function celebrate(x: number, y: number) {
  if (typeof window === 'undefined') return;
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const colors = ['#e5e5e5', '#a3a3a3', '#ffffff', '#737373', '#d4d4d4'];
  for (let i = 0; i < 10; i++) {
    const p = document.createElement('span');
    const size = 4 + Math.random() * 4;
    const dx = (Math.random() - 0.5) * 90;
    const dy = (Math.random() - 0.8) * 90;
    Object.assign(p.style, {
      position: 'fixed', left: `${x}px`, top: `${y}px`, width: `${size}px`, height: `${size}px`,
      borderRadius: '9999px', background: colors[i % colors.length], pointerEvents: 'none',
      zIndex: '9999', transform: 'translate(-50%,-50%)', transition: 'transform 520ms cubic-bezier(.2,.8,.2,1), opacity 520ms ease',
      opacity: '1',
    } as CSSStyleDeclaration);
    document.body.appendChild(p);
    requestAnimationFrame(() => {
      p.style.transform = `translate(calc(-50% + ${dx}px), calc(-50% + ${dy}px)) scale(0.6)`;
      p.style.opacity = '0';
    });
    setTimeout(() => p.remove(), 560);
  }
}

import type { SVGProps } from "react";

const base = { width: 20, height: 20, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 1.8 };

export function PulseIcon(props: SVGProps<SVGSVGElement>) {
  return <svg {...base} {...props}><path d="M3 12h4l2.2-6 4.1 12 2.2-6H21" /></svg>;
}
export function SearchIcon(props: SVGProps<SVGSVGElement>) {
  return <svg {...base} {...props}><circle cx="11" cy="11" r="7" /><path d="m20 20-4-4" /></svg>;
}
export function MemoryIcon(props: SVGProps<SVGSVGElement>) {
  return <svg {...base} {...props}><rect x="5" y="5" width="14" height="14" rx="2" /><path d="M9 9h6v6H9zM9 2v3m6-3v3M9 19v3m6-3v3M2 9h3m-3 6h3m14-6h3m-3 6h3" /></svg>;
}
export function CpuIcon(props: SVGProps<SVGSVGElement>) {
  return <svg {...base} {...props}><rect x="7" y="7" width="10" height="10" rx="1" /><path d="M9 1v3m6-3v3M9 20v3m6-3v3M1 9h3m-3 6h3m16-6h3m-3 6h3" /></svg>;
}
export function ClockIcon(props: SVGProps<SVGSVGElement>) {
  return <svg {...base} {...props}><circle cx="12" cy="12" r="9" /><path d="M12 7v5l3 2" /></svg>;
}
export function AlertIcon(props: SVGProps<SVGSVGElement>) {
  return <svg {...base} {...props}><path d="M12 3 2.8 20h18.4L12 3Z" /><path d="M12 9v5m0 3h.01" /></svg>;
}
export function CheckIcon(props: SVGProps<SVGSVGElement>) {
  return <svg {...base} {...props}><path d="m5 12 4 4L19 6" /></svg>;
}
export function ChevronIcon(props: SVGProps<SVGSVGElement>) {
  return <svg {...base} {...props}><path d="m9 18 6-6-6-6" /></svg>;
}
export function TerminalIcon(props: SVGProps<SVGSVGElement>) {
  return <svg {...base} {...props}><rect x="3" y="4" width="18" height="16" rx="2" /><path d="m7 9 3 3-3 3m5 0h5" /></svg>;
}

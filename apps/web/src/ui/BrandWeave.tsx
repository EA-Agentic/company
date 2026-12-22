/** Decorative linework. Never represents task progress or an activity signal. */
export default function BrandWeave() {
  return <svg className="brand-weave" aria-hidden="true" viewBox="0 0 480 184" fill="none">
  {Array.from({length: 19}, (_, i) =>
    <path key={i} d={`M-8 ${54+i*5} C134 ${-94+i*13} 228 ${310-i*4} 488 ${14+i*6}`}
      stroke="currentColor" strokeWidth="1.25"/>)}
</svg>;
}

export default function Spinner({ size = 24 }: { size?: number }) {
  return (
    <div
      className="inline-block animate-spin rounded-full border-2 border-slate-600 border-t-sky-400"
      style={{ width: size, height: size }}
    />
  )
}

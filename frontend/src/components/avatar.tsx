export function Avatar({
  name,
  color,
  className = "size-9 text-sm",
}: {
  name: string;
  color: string;
  className?: string;
}) {
  return (
    <span
      aria-hidden
      className={`grid shrink-0 place-items-center rounded-full font-semibold text-ink ${className}`}
      style={{ backgroundColor: color }}
    >
      {name[0]}
    </span>
  );
}

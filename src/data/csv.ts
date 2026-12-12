export function csvCell(value: unknown): string {
  let displayed =
    value == null
      ? ""
      : typeof value === "object"
        ? JSON.stringify(value)
        : String(value);
  // Keep untrusted cells as text even when whitespace or format characters hide a formula prefix.
  if (
    /^[\p{White_Space}\p{Cc}\p{Cf}]*[=+\-@＝＋－＠]/u.test(displayed) ||
    /^[\t\r\n]/.test(displayed)
  )
    displayed = `'${displayed}`;
  return `"${displayed.replaceAll('"', '""')}"`;
}

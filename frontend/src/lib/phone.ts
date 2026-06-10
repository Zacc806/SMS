const MOBILE_PREFIXES = new Set([
  "700", "701", "702", "705", "706", "707", "708", "747", "771", "775", "776", "777", "778",
]);

export function normalizeKz(raw: string): string | null {
  const digits = raw.replace(/\D/g, "");
  let national: string;
  if (digits.length === 11 && (digits.startsWith("7") || digits.startsWith("8"))) {
    national = digits.slice(1);
  } else if (digits.length === 10) {
    national = digits;
  } else {
    return null;
  }
  if (!MOBILE_PREFIXES.has(national.slice(0, 3))) {
    return null;
  }
  return `+7${national}`;
}

export function formatPhone(e164: string): string {
  const match = /^\+7(\d{3})(\d{3})(\d{2})(\d{2})$/.exec(e164);
  if (!match) {
    return e164;
  }
  return `+7 ${match[1]} ${match[2]} ${match[3]} ${match[4]}`;
}

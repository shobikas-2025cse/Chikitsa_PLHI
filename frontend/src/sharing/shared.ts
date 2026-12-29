export const labels = {
  basic: 'Basic Patient Information',
  labs: 'Verified Laboratory Results',
  prescriptions: 'Prescription History',
  history: 'Medical History (profile notes)',
  timeline: 'Health Timeline',
  comparison: 'Multi-Report Comparison',
  trends: 'Health Trends',
  documents: 'Original Medical Documents',
};
export type Category = keyof typeof labels;
export type Original = {
  id: string;
  name: string;
  type: string;
  date: string | null;
};
export type Timing = { expires_at: string; server_time: string };
export function deadline(t: Timing, sent = Date.now()) {
  return sent + Date.parse(t.expires_at) - Date.parse(t.server_time);
}
export function remaining(end: number, time = Date.now()) {
  const seconds = Math.max(0, Math.ceil((end - time) / 1000));
  return [
    Math.floor(seconds / 3600),
    Math.floor(seconds / 60) % 60,
    seconds % 60,
  ]
    .map((n) => String(n).padStart(2, '0'))
    .join(':');
}
export function localTime(value: string | null) {
  return value ? new Date(value).toLocaleString() : 'Never';
}
export const primary =
  'inline-flex items-center justify-center gap-2 rounded-xl bg-[#326e60] hover:bg-[#285a4e] text-white text-sm font-semibold px-4 py-2.5 disabled:opacity-50';
export const subtle =
  'inline-flex items-center justify-center gap-2 rounded-xl border border-[#cddfd8] bg-white px-3 py-2 font-semibold text-sm text-[#316b5c] hover:bg-[#eef6f2] disabled:opacity-50';

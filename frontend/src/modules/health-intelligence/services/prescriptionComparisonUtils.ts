export function prescriptionComparisonEmptyMessage(prescriptions: ReadonlyArray<unknown>): string | null {
  return prescriptions.length < 2
    ? 'Two confirmed prescriptions with saved medication items are needed for comparison.'
    : null;
}

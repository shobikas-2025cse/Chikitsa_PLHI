import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Card } from '../../../components';
import {
  fetchPrescriptionComparison,
  type ConfirmedPrescriptionSummary,
  type PrescriptionComparisonRow,
} from '../services/prescriptionComparison';
import { prescriptionComparisonEmptyMessage } from '../services/prescriptionComparisonUtils';

const inputClass = 'mt-1 w-full rounded-lg border border-[#D8E0DA] bg-white px-3 py-2 text-sm text-[#283A35]';

function sourceLabel(prescription: ConfirmedPrescriptionSummary): string {
  const title = prescription.display_name || prescription.file_name || 'Unnamed prescription';
  const orig =
    prescription.file_name && prescription.display_name && prescription.display_name !== prescription.file_name
      ? ` (${prescription.file_name})`
      : '';
  return `${prescription.report_date || 'Date unavailable'} · ${title}${orig}`;
}

function details(item: PrescriptionComparisonRow['previous'][number] | undefined): string {
  if (!item) return 'No matching item in this prescription.';
  return [item.dosage, item.frequency, item.duration, item.instructions].filter(Boolean).join(' · ')
    || 'No additional details recorded.';
}

export function PrescriptionComparisonFeature({ prescriptions }: { prescriptions: ConfirmedPrescriptionSummary[] }) {
  const [previousId, setPreviousId] = useState('');
  const [latestId, setLatestId] = useState('');
  const emptyMessage = prescriptionComparisonEmptyMessage(prescriptions);
  const comparisonQuery = useQuery({
    queryKey: ['health-intelligence', 'prescription-comparison', previousId, latestId],
    queryFn: () => fetchPrescriptionComparison(previousId, latestId),
    enabled: Boolean(previousId && latestId && previousId !== latestId),
  });

  return (
    <Card>
      <h2 className="text-base font-semibold">Prescription comparison</h2>
      <p className="mt-1 text-sm text-[#78847E]">Compare confirmed medication records. Missing details are left unclassified.</p>
      {emptyMessage ? <p className="mt-4 rounded-lg bg-[#F7F8F4] p-3 text-sm text-[#52645C]">{emptyMessage}</p> : <>
        <div className="mt-4 grid gap-4 sm:grid-cols-2">
          <label className="block text-xs font-semibold text-[#52645C]">First prescription
            <select className={inputClass} value={previousId} onChange={(event) => setPreviousId(event.target.value)}>
              <option value="">Choose a prescription</option>
              {prescriptions.map((item) => <option key={item.id} value={item.id}>{sourceLabel(item)}</option>)}
            </select>
          </label>
          <label className="block text-xs font-semibold text-[#52645C]">Second prescription
            <select className={inputClass} value={latestId} onChange={(event) => setLatestId(event.target.value)}>
              <option value="">Choose a prescription</option>
              {prescriptions.map((item) => <option key={item.id} value={item.id}>{sourceLabel(item)}</option>)}
            </select>
          </label>
        </div>
        {previousId && latestId && previousId === latestId && <p role="alert" className="mt-3 text-sm text-amber-800">Choose two different prescriptions.</p>}
        {comparisonQuery.isLoading && <p role="status" className="mt-4 text-sm">Comparing confirmed prescriptions…</p>}
        {comparisonQuery.isError && <p role="alert" className="mt-4 text-sm text-red-700">Could not compare the selected prescriptions. Check that both are confirmed and belong to the same health profile.</p>}
        {comparisonQuery.data && <>
          <p className="mt-4 text-xs text-[#78847E]">Sources: {comparisonQuery.data.previous_prescription.display_name || comparisonQuery.data.previous_prescription.file_name || 'Unnamed prescription'} ({comparisonQuery.data.previous_prescription.report_date || 'date unavailable'}) → {comparisonQuery.data.latest_prescription.display_name || comparisonQuery.data.latest_prescription.file_name || 'Unnamed prescription'} ({comparisonQuery.data.latest_prescription.report_date || 'date unavailable'}). Changes are compared in this selected order.</p>
          {comparisonQuery.data.comparisons.length === 0 ? <p className="mt-3 rounded-lg bg-[#F7F8F4] p-3 text-sm">No confirmed medication items were available for these prescriptions.</p> : <div className="mt-4 space-y-3">
            {comparisonQuery.data.comparisons.map((row) => <section key={row.medicine_name} className="rounded-lg border border-[#E5E9E5] p-3">
              <div className="flex flex-wrap items-center justify-between gap-2"><h3 className="font-semibold">{row.medicine_name}</h3><span className="rounded-full bg-[#F7F8F4] px-2 py-1 text-xs font-medium capitalize">{row.status}</span></div>
              {row.status === 'changed' && <ul className="mt-2 space-y-1 text-sm">{row.field_changes.map((change) => <li key={change.field}><span className="capitalize">{change.field}</span>: {change.previous} → {change.latest}</li>)}</ul>}
              {(row.status === 'continued' || row.status === 'added' || row.status === 'discontinued') && <div className="mt-2 grid gap-2 text-sm sm:grid-cols-2"><p><span className="font-medium">First:</span> {details(row.previous[0])}</p><p><span className="font-medium">Second:</span> {details(row.latest[0])}</p></div>}
              {row.status === 'ambiguous' && <p className="mt-2 text-sm text-[#78847E]">Multiple matching entries were found; no field changes were inferred.</p>}
            </section>)}
          </div>}
        </>}
      </>}
    </Card>
  );
}

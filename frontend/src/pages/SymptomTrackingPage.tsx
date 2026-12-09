import React, { useCallback, useEffect, useState } from 'react';
import { SymptomFilters, type FilterValues } from '../components/symptoms/SymptomFilters';
import { SymptomForm } from '../components/symptoms/SymptomForm';
import { SymptomHistory } from '../components/symptoms/SymptomHistory';
import { SymptomTrends } from '../components/symptoms/SymptomTrends';
import { ApiError } from '../services/api';
import { symptomsApi } from '../services/symptomsApi';
import type {
  ConfirmedMedicationOption,
  SafetyNotice,
  SymptomLog,
  SymptomPayload,
  SymptomSummary,
  SymptomTrends as SymptomTrendsType,
  TrendBucketUnit,
} from '../types/symptoms';

const DEFAULT_FILTERS: FilterValues = {
  q: '',
  severity: '',
  entry_type: '',
  medication_id: '',
  from: '',
  to: '',
};

const PAGE_SIZE = 20;

export const SymptomTrackingPage: React.FC = () => {
  const [medications, setMedications] = useState<ConfirmedMedicationOption[]>([]);
  const [summary, setSummary] = useState<SymptomSummary | null>(null);
  const [trends, setTrends] = useState<SymptomTrendsType | null>(null);
  const [bucket, setBucket] = useState<TrendBucketUnit>('week');

  const [entries, setEntries] = useState<SymptomLog[]>([]);
  const [total, setTotal] = useState(0);
  const [filters, setFilters] = useState<FilterValues>(DEFAULT_FILTERS);
  const [debouncedQ, setDebouncedQ] = useState('');

  const [loadingList, setLoadingList] = useState(true);
  const [loadingMore, setLoadingMore] = useState(false);
  const [listError, setListError] = useState<string | null>(null);

  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [editingEntry, setEditingEntry] = useState<SymptomLog | null>(null);

  const [successMessage, setSuccessMessage] = useState<string | null>(null);
  const [safetyNotice, setSafetyNotice] = useState<SafetyNotice | null>(null);
  const [sessionExpired, setSessionExpired] = useState(false);

  const handleApiFailure = useCallback((err: unknown, fallback: string): string => {
    if (err instanceof ApiError && err.status === 401) {
      setSessionExpired(true);
      return 'Your session has expired. Please sign in again.';
    }
    return err instanceof Error ? err.message : fallback;
  }, []);

  useEffect(() => {
    const timer = window.setTimeout(() => {
      setDebouncedQ(filters.q);
    }, 300);
    return () => window.clearTimeout(timer);
  }, [filters.q]);

  const loadSummaryAndTrends = useCallback(async () => {
    try {
      const [meds, sum, tr] = await Promise.all([
        symptomsApi.listConfirmedMedications(),
        symptomsApi.getSummary(),
        symptomsApi.getTrends({ bucket }),
      ]);
      setMedications(meds);
      setSummary(sum);
      setTrends(tr);
    } catch (err) {
      handleApiFailure(err, 'Unable to load symptom summary.');
    }
  }, [bucket, handleApiFailure]);

  const loadHistory = useCallback(
    async (offset: number, append: boolean) => {
      if (append) setLoadingMore(true);
      else setLoadingList(true);
      setListError(null);
      try {
        const res = await symptomsApi.listSymptoms({
          limit: PAGE_SIZE,
          offset,
          severity: filters.severity,
          entry_type: filters.entry_type,
          medication_id: filters.medication_id,
          from: filters.from ? new Date(`${filters.from}T00:00:00`).toISOString() : undefined,
          to: filters.to ? new Date(`${filters.to}T23:59:59`).toISOString() : undefined,
          q: debouncedQ,
        });
        setEntries((prev) => (append ? [...prev, ...res.items] : res.items));
        setTotal(res.total);
      } catch (err) {
        setListError(handleApiFailure(err, 'Could not load symptom history.'));
      } finally {
        setLoadingList(false);
        setLoadingMore(false);
      }
    },
    [debouncedQ, filters.entry_type, filters.from, filters.medication_id, filters.severity, filters.to, handleApiFailure],
  );

  useEffect(() => {
    void loadSummaryAndTrends();
  }, [loadSummaryAndTrends]);

  useEffect(() => {
    void loadHistory(0, false);
  }, [loadHistory]);

  const handleSave = async (payload: SymptomPayload): Promise<boolean> => {
    setSubmitting(true);
    setFormError(null);
    setSuccessMessage(null);
    try {
      const result = editingEntry
        ? await symptomsApi.updateSymptom(editingEntry.id, payload)
        : await symptomsApi.createSymptom(payload);

      setSafetyNotice(result.safety_notice.level !== 'none' ? result.safety_notice : null);
      setSuccessMessage(editingEntry ? 'Symptom entry updated.' : 'Symptom entry saved.');
      setEditingEntry(null);
      await Promise.all([loadSummaryAndTrends(), loadHistory(0, false)]);
      return true;
    } catch (err) {
      setFormError(handleApiFailure(err, 'Could not save your symptom entry.'));
      return false;
    } finally {
      setSubmitting(false);
    }
  };

  const handleDelete = async (id: string) => {
    setSuccessMessage(null);
    try {
      await symptomsApi.deleteSymptom(id);
      setSuccessMessage('Symptom entry deleted.');
      if (editingEntry?.id === id) setEditingEntry(null);
      await Promise.all([loadSummaryAndTrends(), loadHistory(0, false)]);
    } catch (err) {
      setListError(handleApiFailure(err, 'Could not delete symptom entry.'));
    }
  };

  return (
    <div className="space-y-6">
      <header className="space-y-2">
        <h1 className="text-2xl font-bold text-slate-900">Symptom &amp; Side-effect Tracking</h1>
        <aside
          role="note"
          aria-label="Symptom Tracking Disclaimer"
          className="rounded-md border border-amber-300 bg-amber-50 p-3 text-sm text-amber-950"
        >
          Symptom entries are user-reported records for personal health tracking. They do not
          constitute a medical diagnosis or confirm medication side effects. Consult a qualified
          healthcare professional for medical concerns.
        </aside>
      </header>

      {sessionExpired && (
        <div role="alert" className="rounded-md border border-rose-300 bg-rose-50 p-3 text-sm text-rose-900">
          Your session has expired. Please sign in again to continue managing your symptom records.
        </div>
      )}

      {safetyNotice && safetyNotice.message && (
        <div role="alert" className="rounded-md border border-amber-400 bg-amber-50 p-4 text-sm text-amber-950">
          {safetyNotice.message}
        </div>
      )}

      {successMessage && (
        <div role="status" className="rounded-md border border-emerald-300 bg-emerald-50 p-3 text-sm text-emerald-950">
          {successMessage}
        </div>
      )}

      <SymptomTrends
        summary={summary}
        trends={trends}
        bucket={bucket}
        onBucketChange={setBucket}
      />

      <SymptomForm
        confirmedMedications={medications}
        editingEntry={editingEntry}
        submitting={submitting}
        errorMessage={formError}
        onSubmit={handleSave}
        onCancelEdit={() => setEditingEntry(null)}
        onOrganiseNotes={(text) => symptomsApi.organiseFreeText(text)}
        showAiOrganise={false}
      />

      <SymptomFilters
        values={filters}
        medications={medications}
        onChange={setFilters}
        onReset={() => setFilters(DEFAULT_FILTERS)}
      />

      <SymptomHistory
        entries={entries}
        total={total}
        loading={loadingList}
        loadingMore={loadingMore}
        error={listError}
        onRetry={() => void loadHistory(0, false)}
        onLoadMore={() => void loadHistory(entries.length, true)}
        onEdit={(entry) => {
          setEditingEntry(entry);
          setFormError(null);
        }}
        onConfirmDelete={handleDelete}
      />
    </div>
  );
};

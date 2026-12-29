import { ShareButton } from '../../../sharing/ShareButton';
import { useState, type ChangeEvent, type FormEvent } from 'react';
import {
  Archive,
  ArchiveRestore,
  CheckCircle2,
  Pencil,
  Plus,
  ShieldCheck,
  UserPlus,
  Users,
} from 'lucide-react';
import {
  AuthRequiredState,
  Card,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
} from '../../../components';
import { useDocumentTitle } from '../../../hooks/useDocumentTitle';
import {
  formatProfileDemographics,
  formatRelationshipLabel,
  formatSexCategoryLabel,
  useActiveProfile,
} from '../context/ActiveProfileContext';
import { formatReportDate } from '../components/recordDisplayUtils';
import {
  extractApiErrorMessage,
  isUnauthenticatedError,
} from '../services/healthIntelligenceService';
import {
  archiveFamilyProfile,
  createFamilyProfile,
  restoreFamilyProfile,
  updateFamilyProfile,
} from '../services/healthProfiles';
import type {
  FamilyProfile,
  FamilyRelationship,
  PregnancyStatus,
  SexCategory,
} from '../types/health.types';

const RELATIONSHIPS: Array<{ value: FamilyRelationship; label: string }> = [
  { value: 'self', label: 'Self (Account Owner)' },
  { value: 'father', label: 'Father' },
  { value: 'mother', label: 'Mother' },
  { value: 'spouse', label: 'Spouse' },
  { value: 'brother', label: 'Brother' },
  { value: 'sister', label: 'Sister' },
  { value: 'child', label: 'Child' },
  { value: 'other', label: 'Other Family Member' },
];

const SEX_OPTIONS: Array<{ value: SexCategory | ''; label: string }> = [
  { value: '', label: 'Select if known (for clinical reference intervals)' },
  { value: 'female', label: 'Female' },
  { value: 'male', label: 'Male' },
  { value: 'intersex', label: 'Intersex' },
  { value: 'unspecified', label: 'Prefer not to specify / Unspecified' },
];

const PREGNANCY_OPTIONS: Array<{ value: PregnancyStatus | ''; label: string }> = [
  { value: '', label: 'Not specified' },
  { value: 'not_pregnant', label: 'Not pregnant' },
  { value: 'pregnant_trimester_1', label: 'Pregnant — First Trimester' },
  { value: 'pregnant_trimester_2', label: 'Pregnant — Second Trimester' },
  { value: 'pregnant_trimester_3', label: 'Pregnant — Third Trimester' },
  { value: 'postpartum', label: 'Postpartum' },
];

interface FormState {
  full_name: string;
  relationship: FamilyRelationship;
  date_of_birth: string;
  sex_category: SexCategory | '';
  pregnancy_status: PregnancyStatus | '';
  photo_url: string;
  clinical_notes: string;
}

const EMPTY_FORM: FormState = {
  full_name: '',
  relationship: 'self',
  date_of_birth: '',
  sex_category: '',
  pregnancy_status: '',
  photo_url: '',
  clinical_notes: '',
};

function profileToForm(profile: FamilyProfile): FormState {
  return {
    full_name: profile.full_name,
    relationship: (profile.relationship as FamilyRelationship) || 'other',
    date_of_birth: profile.date_of_birth ? profile.date_of_birth.slice(0, 10) : '',
    sex_category: (profile.sex_category as SexCategory) || '',
    pregnancy_status: (profile.pregnancy_status as PregnancyStatus) || '',
    photo_url: profile.photo_url || '',
    clinical_notes: profile.clinical_notes || '',
  };
}

function getInitials(name: string): string {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() ?? '')
    .join('');
}

export function FamilyProfilesPage() {
  useDocumentTitle('Family Members');
  const {
    profiles,
    allProfiles,
    activeProfileId,
    isLoading,
    isError,
    setActiveProfileId,
    refreshProfiles,
  } = useActiveProfile();

  const [showArchived, setShowArchived] = useState(false);
  const [formOpen, setFormOpen] = useState(false);
  const [editingProfileId, setEditingProfileId] = useState<string | null>(null);
  const [formState, setFormState] = useState<FormState>(EMPTY_FORM);
  const [saving, setSaving] = useState(false);
  const [busyId, setBusyId] = useState<string | null>(null);
  const [errorMessage, setErrorMessage] = useState('');
  const [successMessage, setSuccessMessage] = useState('');

  const archivedProfiles = allProfiles.filter((p) => p.is_archived);
  const hasExtendedWarning = allProfiles.some((p) => p.schema_extended === false);

  const openAddForm = () => {
    setEditingProfileId(null);
    setFormState({
      ...EMPTY_FORM,
      relationship: allProfiles.length === 0 ? 'self' : 'father',
    });
    setErrorMessage('');
    setSuccessMessage('');
    setFormOpen(true);
  };

  const openEditForm = (profile: FamilyProfile) => {
    setEditingProfileId(profile.id);
    setFormState(profileToForm(profile));
    setErrorMessage('');
    setSuccessMessage('');
    setFormOpen(true);
  };

  const handlePhotoSelect = (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0];
    if (!file) return;
    if (!['image/jpeg', 'image/png', 'image/webp'].includes(file.type)) {
      setErrorMessage('Profile photo must be a JPG, PNG, or WebP image.');
      return;
    }
    if (file.size > 200 * 1024) {
      setErrorMessage('Profile photo must be 200 KB or smaller.');
      return;
    }
    const reader = new FileReader();
    reader.onload = () => {
      if (typeof reader.result === 'string') {
        setFormState((prev) => ({ ...prev, photo_url: reader.result as string }));
        setErrorMessage('');
      }
    };
    reader.readAsDataURL(file);
  };

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const trimmedName = formState.full_name.trim();
    if (!trimmedName) {
      setErrorMessage('Full name is required.');
      return;
    }
    setSaving(true);
    setErrorMessage('');
    setSuccessMessage('');
    try {
      if (editingProfileId) {
        const updated = await updateFamilyProfile(editingProfileId, {
          full_name: trimmedName,
          relationship: formState.relationship,
          date_of_birth: formState.date_of_birth || null,
          sex_category: formState.sex_category || null,
          pregnancy_status:
            formState.sex_category === 'male'
              ? null
              : formState.pregnancy_status || null,
          photo_url: formState.photo_url.trim() || null,
          clinical_notes: formState.clinical_notes.trim() || null,
        });
        await refreshProfiles();
        setFormOpen(false);
        setEditingProfileId(null);
        setSuccessMessage(`Updated family profile for ${updated.full_name}.`);
      } else {
        const created = await createFamilyProfile({
          full_name: trimmedName,
          relationship: formState.relationship,
          date_of_birth: formState.date_of_birth || null,
          sex_category: formState.sex_category || null,
          pregnancy_status:
            formState.sex_category === 'male'
              ? null
              : formState.pregnancy_status || null,
          photo_url: formState.photo_url.trim() || null,
          clinical_notes: formState.clinical_notes.trim() || null,
        });
        await refreshProfiles();
        setActiveProfileId(created.id);
        setFormOpen(false);
        setSuccessMessage(
          `Added ${created.full_name} (${formatRelationshipLabel(created.relationship)}) and switched active profile.`
        );
      }
    } catch (error) {
      setErrorMessage(
        extractApiErrorMessage(error, 'Could not save the family profile.')
      );
    } finally {
      setSaving(false);
    }
  };

  const handleArchiveToggle = async (profile: FamilyProfile, archive: boolean) => {
    setBusyId(profile.id);
    setErrorMessage('');
    setSuccessMessage('');
    try {
      const updated = archive
        ? await archiveFamilyProfile(profile.id)
        : await restoreFamilyProfile(profile.id);
      await refreshProfiles();
      setSuccessMessage(
        archive
          ? `Archived ${updated.full_name}. Their verified medical records remain preserved.`
          : `Restored ${updated.full_name} to active family profiles.`
      );
    } catch (error) {
      setErrorMessage(
        extractApiErrorMessage(error, 'Could not update archive status.')
      );
    } finally {
      setBusyId(null);
    }
  };

  return (
    <div className="space-y-6">
      <PageHeader
        title="Family Health Profiles"
        subtitle="Manage individual health profiles for yourself and family members under one account with strict record isolation."
        actions={
          <div className="flex flex-wrap gap-2">
          <ShareButton />
          <button
            type="button"
            onClick={openAddForm}
            className="inline-flex items-center gap-2 rounded-lg bg-[#3F806F] px-3.5 py-2 text-sm font-medium text-white hover:bg-[#356c5e]"
          >
            <UserPlus className="h-4 w-4" aria-hidden="true" />
            Add Family Member
          </button>
          </div>
        }
      />

      <div className="flex items-start gap-2.5 rounded-xl border border-[#D4E4DC] bg-[#E5EEE7]/70 px-4 py-3 text-xs text-[#283A35]">
        <ShieldCheck className="mt-0.5 h-4 w-4 shrink-0 text-[#3F806F]" aria-hidden="true" />
        <p>
          Each family member maintains strictly isolated documents, verified lab
          records, trends, comparisons, and copilot queries. Age is calculated
          dynamically from date of birth and demographic details are never
          guessed from a person&apos;s name.
        </p>
      </div>

      {hasExtendedWarning ? (
        <div
          role="alert"
          className="rounded-xl border border-amber-200 bg-amber-50 px-4 py-3 text-xs text-amber-900"
        >
          Extended family metadata columns (relationship, date of birth, sex
          category, archive state) are waiting for the SQL migration{' '}
          <code>database/migrations/20261216_family_profiles_and_reference_ranges.sql</code>{' '}
          to be applied in Supabase. Basic profile creation and isolation continue
          working safely.
        </div>
      ) : null}

      {errorMessage ? (
        <div
          role="alert"
          className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-3 text-sm text-rose-800"
        >
          {errorMessage}
        </div>
      ) : null}

      {successMessage ? (
        <div
          role="status"
          className="rounded-lg border border-[#D4E4DC] bg-[#E5EEE7] px-4 py-3 text-sm text-[#283A35]"
        >
          {successMessage}
        </div>
      ) : null}

      {formOpen ? (
        <Card className="space-y-4">
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-base font-semibold text-[#283A35]">
              {editingProfileId ? 'Edit Family Member' : 'Add Family Member'}
            </h2>
            <button
              type="button"
              onClick={() => {
                setFormOpen(false);
                setEditingProfileId(null);
              }}
              className="text-xs font-medium text-[#78847E] hover:text-[#283A35]"
            >
              Cancel
            </button>
          </div>

          <form onSubmit={handleSubmit} className="space-y-4">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
              <div>
                <label
                  htmlFor="profile-full-name"
                  className="mb-1.5 block text-xs font-semibold text-[#283A35]"
                >
                  Full name *
                </label>
                <input
                  id="profile-full-name"
                  type="text"
                  required
                  value={formState.full_name}
                  onChange={(e) =>
                    setFormState((prev) => ({ ...prev, full_name: e.target.value }))
                  }
                  placeholder="e.g. Karthiyayini"
                  className="w-full rounded-lg border border-[#D8E0DA] bg-white px-3 py-2 text-sm text-[#283A35]"
                />
              </div>

              <div>
                <label
                  htmlFor="profile-relationship"
                  className="mb-1.5 block text-xs font-semibold text-[#283A35]"
                >
                  Relationship to account owner *
                </label>
                <select
                  id="profile-relationship"
                  value={formState.relationship}
                  onChange={(e) =>
                    setFormState((prev) => ({
                      ...prev,
                      relationship: e.target.value as FamilyRelationship,
                    }))
                  }
                  className="w-full rounded-lg border border-[#D8E0DA] bg-white px-3 py-2 text-sm text-[#283A35]"
                >
                  {RELATIONSHIPS.map((rel) => (
                    <option key={rel.value} value={rel.value}>
                      {rel.label}
                    </option>
                  ))}
                </select>
              </div>

              <div>
                <label
                  htmlFor="profile-dob"
                  className="mb-1.5 block text-xs font-semibold text-[#283A35]"
                >
                  Date of birth (age calculated automatically)
                </label>
                <input
                  id="profile-dob"
                  type="date"
                  max={new Date().toISOString().slice(0, 10)}
                  value={formState.date_of_birth}
                  onChange={(e) =>
                    setFormState((prev) => ({
                      ...prev,
                      date_of_birth: e.target.value,
                    }))
                  }
                  className="w-full rounded-lg border border-[#D8E0DA] bg-white px-3 py-2 text-sm text-[#283A35]"
                />
              </div>

              <div>
                <label
                  htmlFor="profile-sex"
                  className="mb-1.5 block text-xs font-semibold text-[#283A35]"
                >
                  Sex category (for clinical reference intervals)
                </label>
                <select
                  id="profile-sex"
                  value={formState.sex_category}
                  onChange={(e) => {
                    const nextSex = e.target.value as SexCategory | '';
                    setFormState((prev) => ({
                      ...prev,
                      sex_category: nextSex,
                      pregnancy_status:
                        nextSex === 'male' ? '' : prev.pregnancy_status,
                    }));
                  }}
                  className="w-full rounded-lg border border-[#D8E0DA] bg-white px-3 py-2 text-sm text-[#283A35]"
                >
                  {SEX_OPTIONS.map((opt) => (
                    <option key={opt.value || 'unset'} value={opt.value}>
                      {opt.label}
                    </option>
                  ))}
                </select>
              </div>

              {formState.sex_category !== 'male' ? (
                <div>
                  <label
                    htmlFor="profile-pregnancy"
                    className="mb-1.5 block text-xs font-semibold text-[#283A35]"
                  >
                    Pregnancy status (optional, if clinically relevant)
                  </label>
                  <select
                    id="profile-pregnancy"
                    value={formState.pregnancy_status}
                    onChange={(e) =>
                      setFormState((prev) => ({
                        ...prev,
                        pregnancy_status: e.target.value as PregnancyStatus | '',
                      }))
                    }
                    className="w-full rounded-lg border border-[#D8E0DA] bg-white px-3 py-2 text-sm text-[#283A35]"
                  >
                    {PREGNANCY_OPTIONS.map((opt) => (
                      <option key={opt.value || 'unset'} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
              ) : null}

              <div>
                <label
                  htmlFor="profile-photo-input"
                  className="mb-1.5 block text-xs font-semibold text-[#283A35]"
                >
                  Profile photo (optional)
                </label>
                <div className="flex items-center gap-2">
                  <input
                    id="profile-photo-input"
                    type="file"
                    accept="image/jpeg,image/png,image/webp"
                    onChange={handlePhotoSelect}
                    className="w-full text-xs text-[#52645C]"
                  />
                  {formState.photo_url ? (
                    <button
                      type="button"
                      onClick={() =>
                        setFormState((prev) => ({ ...prev, photo_url: '' }))
                      }
                      className="shrink-0 text-xs font-medium text-rose-700 hover:underline"
                    >
                      Remove
                    </button>
                  ) : null}
                </div>
              </div>
            </div>

            <div>
              <label
                htmlFor="profile-notes"
                className="mb-1.5 block text-xs font-semibold text-[#283A35]"
              >
                Relevant clinical notes (optional)
              </label>
              <input
                id="profile-notes"
                type="text"
                maxLength={500}
                value={formState.clinical_notes}
                onChange={(e) =>
                  setFormState((prev) => ({
                    ...prev,
                    clinical_notes: e.target.value,
                  }))
                }
                placeholder="Optional clinical context relevant to lab reference ranges"
                className="w-full rounded-lg border border-[#D8E0DA] bg-white px-3 py-2 text-sm text-[#283A35]"
              />
            </div>

            <div className="flex items-center gap-3">
              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-2 rounded-lg bg-[#3F806F] px-4 py-2 text-sm font-semibold text-white hover:bg-[#356c5e] disabled:opacity-50"
              >
                <Plus className="h-4 w-4" aria-hidden="true" />
                {saving
                  ? 'Saving...'
                  : editingProfileId
                    ? 'Save Changes'
                    : 'Create Family Profile'}
              </button>
            </div>
          </form>
        </Card>
      ) : null}

      {isLoading ? (
        <LoadingState label="Loading family health profiles..." />
      ) : isError ? (
        isUnauthenticatedError(null) ? (
          <AuthRequiredState featureName="family health profiles" />
        ) : (
          <ErrorState
            message="Could not load family health profiles."
            onRetry={() => void refreshProfiles()}
          />
        )
      ) : profiles.length === 0 ? (
        <EmptyState
          title="No active family profiles yet"
          description="Create a health profile for yourself or a family member to upload reports and track verified records."
          action={
            <button
              type="button"
              onClick={openAddForm}
              className="rounded-lg bg-[#3F806F] px-4 py-2 text-sm font-semibold text-white hover:bg-[#356c5e]"
            >
              Add Family Member
            </button>
          }
        />
      ) : (
        <div className="grid gap-4 md:grid-cols-2">
          {profiles.map((profile) => {
            const isActive = profile.id === activeProfileId;
            const sexLabel = formatSexCategoryLabel(profile.sex_category);
            return (
              <Card
                key={profile.id}
                className={`flex flex-col justify-between gap-4 ${
                  isActive
                    ? 'border-[#3F806F] bg-[#E5EEE7]/35 ring-1 ring-[#3F806F]/30'
                    : ''
                }`}
              >
                <div className="flex items-start gap-3.5">
                  {profile.photo_url ? (
                    <img
                      src={profile.photo_url}
                      alt={profile.full_name}
                      className="h-12 w-12 shrink-0 rounded-full border border-[#D4E4DC] object-cover"
                    />
                  ) : (
                    <div className="flex h-12 w-12 shrink-0 items-center justify-center rounded-full border border-[#D4E4DC] bg-[#E5EEE7] text-sm font-semibold text-[#283A35]">
                      {getInitials(profile.full_name) || (
                        <Users className="h-5 w-5 text-[#3F806F]" />
                      )}
                    </div>
                  )}

                  <div className="min-w-0 flex-1 space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <h3 className="truncate text-base font-semibold text-[#283A35]">
                        {profile.full_name}
                      </h3>
                      <span className="rounded-full border border-[#D4E4DC] bg-[#F7F8F4] px-2.5 py-0.5 text-xs font-medium text-[#283A35]">
                        {formatRelationshipLabel(profile.relationship)}
                      </span>
                      {isActive ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-[#3F806F] px-2.5 py-0.5 text-xs font-semibold text-white">
                          <CheckCircle2 className="h-3 w-3" aria-hidden="true" />
                          Active Profile
                        </span>
                      ) : null}
                    </div>

                    <p className="text-xs text-[#52645C]">
                      {formatProfileDemographics(profile) || 'No demographic metadata recorded'}
                    </p>

                    <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-[#78847E]">
                      <span>
                        DOB:{' '}
                        {profile.date_of_birth
                          ? `${formatReportDate(profile.date_of_birth)} (${profile.age_years ?? '—'} yrs)`
                          : 'Not recorded'}
                      </span>
                      <span>Sex category: {sexLabel ?? 'Not recorded'}</span>
                    </div>

                    {profile.clinical_notes ? (
                      <p className="text-xs text-[#52645C]">
                        Notes: {profile.clinical_notes}
                      </p>
                    ) : null}
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-2 border-t border-[#E5E9E5] pt-3">
                  <button
                    type="button"
                    disabled={isActive}
                    onClick={() => setActiveProfileId(profile.id)}
                    className={`rounded-lg px-3 py-1.5 text-xs font-semibold ${
                      isActive
                        ? 'border border-[#D4E4DC] bg-[#E5EEE7] text-[#3F806F]'
                        : 'bg-[#3F806F] text-white hover:bg-[#356c5e]'
                    }`}
                  >
                    {isActive ? 'Currently Active' : 'Switch to Profile'}
                  </button>
                  <ShareButton profile={profile} />

                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => openEditForm(profile)}
                      className="inline-flex items-center gap-1 rounded-lg border border-[#E5E9E5] bg-white px-2.5 py-1.5 text-xs font-medium text-[#283A35] hover:bg-[#F7F8F4]"
                    >
                      <Pencil className="h-3.5 w-3.5 text-[#3F806F]" aria-hidden="true" />
                      Edit
                    </button>
                    {profiles.length > 1 ? (
                      <button
                        type="button"
                        disabled={busyId === profile.id}
                        onClick={() => void handleArchiveToggle(profile, true)}
                        className="inline-flex items-center gap-1 rounded-lg border border-[#E5E9E5] bg-white px-2.5 py-1.5 text-xs font-medium text-[#78847E] hover:bg-[#F7F8F4] disabled:opacity-50"
                      >
                        <Archive className="h-3.5 w-3.5" aria-hidden="true" />
                        Archive
                      </button>
                    ) : null}
                  </div>
                </div>
              </Card>
            );
          })}
        </div>
      )}

      {archivedProfiles.length > 0 ? (
        <div className="space-y-3 pt-2">
          <button
            type="button"
            onClick={() => setShowArchived((prev) => !prev)}
            className="text-xs font-semibold text-[#52645C] underline hover:text-[#283A35]"
          >
            {showArchived
              ? `Hide archived profiles (${archivedProfiles.length})`
              : `Show archived profiles (${archivedProfiles.length})`}
          </button>

          {showArchived ? (
            <div className="grid gap-3 md:grid-cols-2">
              {archivedProfiles.map((profile) => (
                <Card
                  key={profile.id}
                  className="flex items-center justify-between gap-3 bg-[#F7F8F4]/70 opacity-85"
                >
                  <div className="min-w-0">
                    <p className="truncate text-sm font-semibold text-[#283A35]">
                      {profile.full_name}
                    </p>
                    <p className="text-xs text-[#78847E]">
                      {formatRelationshipLabel(profile.relationship)} · Archived
                      (records retained)
                    </p>
                  </div>
                  <button
                    type="button"
                    disabled={busyId === profile.id}
                    onClick={() => void handleArchiveToggle(profile, false)}
                    className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-[#D4E4DC] bg-white px-3 py-1.5 text-xs font-semibold text-[#3F806F] hover:bg-[#E5EEE7]"
                  >
                    <ArchiveRestore className="h-3.5 w-3.5" aria-hidden="true" />
                    Restore
                  </button>
                </Card>
              ))}
            </div>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}

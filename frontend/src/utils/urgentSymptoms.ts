/**
 * Client-side instant neutral safety feedback matching backend/services/urgent_symptoms.py.
 * REQUIRES REVIEW BY A QUALIFIED CLINICIAN BEFORE LAUNCH.
 * Not exhaustive and not an emergency detection system.
 */

import type { SafetyNotice, SeverityLevel } from '../types/symptoms';

const EMERGENCY_NUMBER = '112';

const URGENT_PHRASES = [
  'chest pain',
  'chest tightness',
  'difficulty breathing',
  'shortness of breath',
  'trouble breathing',
  'cannot breathe',
  'severe allergic reaction',
  'anaphylaxis',
  'swelling of face',
  'swelling of throat',
  'swollen tongue',
  'fainting',
  'loss of consciousness',
  'passed out',
  'seizure',
  'convulsion',
  'severe bleeding',
  'heavy bleeding',
  'coughing up blood',
  'vomiting blood',
  'sudden weakness on one side',
  'slurred speech',
];

const SELF_HARM_PHRASES = [
  'thoughts of self-harm',
  'self-harm',
  'self harm',
  'hurt myself',
  'kill myself',
  'end my life',
  'suicidal',
  'suicide',
];

export function evaluateInstantSafetyNotice(
  symptomName: string,
  description: string,
  severity: SeverityLevel,
): SafetyNotice {
  const combined = `${symptomName} ${description}`.toLowerCase();

  if (SELF_HARM_PHRASES.some((phrase) => combined.includes(phrase))) {
    return {
      level: 'self_harm',
      message:
        'If you are experiencing thoughts of self-harm or severe distress, please reach out to a trusted person, a healthcare professional, or local crisis support resources right away. In India, you can also call the national emergency number 112.',
      emergency_number: EMERGENCY_NUMBER,
    };
  }

  if (severity === 'severe' || URGENT_PHRASES.some((phrase) => combined.includes(phrase))) {
    return {
      level: 'urgent',
      message:
        'If this is severe, sudden, or worrying, seek medical attention promptly or contact local emergency services. In India, the emergency number is 112.',
      emergency_number: EMERGENCY_NUMBER,
    };
  }

  return { level: 'none', message: null, emergency_number: null };
}

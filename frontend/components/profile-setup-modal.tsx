'use client';

import React, { useState } from 'react';

type ProfileSetupModalProps = {
  isOpen: boolean;
  onClose: () => void;
  onComplete: (profile: Record<string, any>) => void;
};

type FormField =
  | { name: string; type: 'select'; label: string; options: string[] }
  | { name: string; type: 'date'; label: string }
  | { name: string; type: 'number'; label: string; placeholder: string };

type FormStep = {
  title: string;
  description?: string;
  fields: FormField[];
};

export function ProfileSetupModal({ isOpen, onClose, onComplete }: ProfileSetupModalProps) {
  const [profile, setProfile] = useState<Record<string, any>>({});
  const [step, setStep] = useState(0);
  const [isSubmitting, setIsSubmitting] = useState(false);

  if (!isOpen) return null;

  const steps: FormStep[] = [
    {
      title: 'Basic information',
      fields: [
        { name: 'sex', type: 'select', label: 'Sex', options: ['Male', 'Female', 'Other'] },
        { name: 'date_of_birth', type: 'date', label: 'Date of birth' },
        { name: 'height_cm', type: 'number', label: 'Height (cm)', placeholder: '180' },
        { name: 'weight_kg', type: 'number', label: 'Current weight (kg)', placeholder: '75' },
      ],
    },
    {
      title: 'Training profile',
      fields: [
        { name: 'primary_sport', type: 'select', label: 'Primary sport', options: ['Running', 'Cycling', 'Triathlon', 'Other'] },
        { name: 'experience_level', type: 'select', label: 'Experience level', options: ['Beginner', 'Intermediate', 'Advanced', 'Elite'] },
        { name: 'primary_goal', type: 'select', label: 'Primary goal', options: ['10K', 'Half Marathon', 'Marathon', '70.3', 'Ironman', 'FTP', 'General Fitness'] },
      ],
    },
    {
      title: 'Physiology',
      description: 'Optional: If you have measured these values (e.g., from a lab test or Garmin)',
      fields: [
        { name: 'measured_max_hr', type: 'number', label: 'Max HR (bpm)', placeholder: '190' },
        { name: 'resting_hr', type: 'number', label: 'Resting HR (bpm)', placeholder: '60' },
        { name: 'threshold_hr', type: 'number', label: 'Threshold HR (bpm)', placeholder: 'Optional' },
        { name: 'threshold_pace', type: 'number', label: 'Threshold pace (sec/km)', placeholder: 'Optional' },
        { name: 'ftp', type: 'number', label: 'FTP (watts)', placeholder: 'Optional' },
        { name: 'vo2_max', type: 'number', label: 'VO2 Max (ml/kg/min)', placeholder: 'Optional' },
      ],
    },
    {
      title: 'Current status',
      fields: [
        { name: 'training_block', type: 'select', label: 'Training block', options: ['Base', 'Build', 'Peak', 'Recovery', 'Off-season'] },
        { name: 'race_date', type: 'date', label: 'Next race date (optional)' },
      ],
    },
  ];

  const currentStep = steps[step];

  const handleFieldChange = (fieldName: string, value: any) => {
    setProfile((prev) => ({ ...prev, [fieldName]: value }));
  };

  const handleNext = () => {
    if (step < steps.length - 1) {
      setStep(step + 1);
    }
  };

  const handleBack = () => {
    if (step > 0) {
      setStep(step - 1);
    }
  };

  const handleSubmit = async () => {
    setIsSubmitting(true);
    try {
      await onComplete(profile);
      setProfile({});
      setStep(0);
      onClose();
    } finally {
      setIsSubmitting(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50">
      <div className="w-full max-w-md rounded-lg bg-zinc-900 p-6 shadow-lg">
        <h2 className="mb-2 text-lg font-semibold text-white">{currentStep?.title}</h2>
        {currentStep?.description && <p className="mb-6 text-sm text-zinc-400">{currentStep.description}</p>}

        <div className="space-y-4">
          {currentStep?.fields.map((field) => (
            <div key={field.name} className="flex flex-col gap-2">
              <label className="text-sm font-medium text-zinc-300">{field.label}</label>

              {field.type === 'select' && (
                <select
                  value={profile[field.name] ?? ''}
                  onChange={(e) => handleFieldChange(field.name, e.target.value)}
                  className="rounded border border-zinc-600 bg-zinc-800 px-3 py-2 text-white focus:border-blue-500 focus:outline-none"
                >
                  <option value="">Select an option</option>
                  {(field as any).options.map((opt: string) => (
                    <option key={opt} value={opt}>
                      {opt}
                    </option>
                  ))}
                </select>
              )}

              {field.type === 'date' && (
                <input
                  type="date"
                  value={profile[field.name] ?? ''}
                  onChange={(e) => handleFieldChange(field.name, e.target.value)}
                  className="rounded border border-zinc-600 bg-zinc-800 px-3 py-2 text-white focus:border-blue-500 focus:outline-none"
                />
              )}

              {field.type === 'number' && (
                <input
                  type="number"
                  placeholder={(field as any).placeholder}
                  value={profile[field.name] ?? ''}
                  onChange={(e) => handleFieldChange(field.name, e.target.value ? parseFloat(e.target.value) : '')}
                  className="rounded border border-zinc-600 bg-zinc-800 px-3 py-2 text-white placeholder-zinc-500 focus:border-blue-500 focus:outline-none"
                />
              )}
            </div>
          ))}
        </div>

        <div className="mt-6 flex gap-3">
          <button
            onClick={handleBack}
            disabled={step === 0}
            className="flex-1 rounded bg-zinc-700 px-4 py-2 text-sm font-medium text-white disabled:opacity-50 hover:bg-zinc-600"
          >
            Back
          </button>

          {step === steps.length - 1 ? (
            <button
              onClick={handleSubmit}
              disabled={isSubmitting}
              className="flex-1 rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white disabled:opacity-50 hover:bg-blue-500"
            >
              {isSubmitting ? 'Submitting...' : 'Complete'}
            </button>
          ) : (
            <button
              onClick={handleNext}
              className="flex-1 rounded bg-blue-600 px-4 py-2 text-sm font-medium text-white hover:bg-blue-500"
            >
              Next
            </button>
          )}
        </div>

        <button
          onClick={onClose}
          className="mt-4 w-full rounded bg-zinc-800 px-4 py-2 text-sm font-medium text-zinc-400 hover:bg-zinc-700"
        >
          Cancel
        </button>
      </div>
    </div>
  );
}

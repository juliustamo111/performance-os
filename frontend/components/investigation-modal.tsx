'use client';

import React, { useState } from 'react';

type InvestigationModalProps = {
  isOpen: boolean;
  workoutId: string;
  workoutDuration: number;
  onClose: () => void;
  onComplete: (data: Record<string, any>) => void;
};

type FormField = 
  | { name: string; type: 'rating'; label: string; options: number[] }
  | { name: string; type: 'buttons'; label: string; options: string[]; mapping: Record<string, string> }
  | { name: string; type: 'number'; label: string; placeholder: string }
  | { name: string; type: 'select'; label: string; options: string[] }
  | { name: string; type: 'checkbox'; label: string };

type FormStep = {
  title: string;
  description: string;
  fields: FormField[];
};

export function InvestigationModal({ isOpen, workoutId, workoutDuration, onClose, onComplete }: InvestigationModalProps) {
  const [step, setStep] = useState(0);
  const [data, setData] = useState<Record<string, any>>({});
  const [isSubmitting, setIsSubmitting] = useState(false);

  if (!isOpen) return null;

  const isLongSession = workoutDuration >= 3600; // >= 60 minutes

  const baseSteps: FormStep[] = [
    {
      title: 'How did today feel?',
      description: 'Rate your satisfaction with the session',
      fields: [
        {
          name: 'satisfaction_rating',
          type: 'rating',
          label: 'Overall satisfaction',
          options: [1, 2, 3, 4, 5],
        },
      ],
    },
    {
      title: 'Physical condition',
      description: 'How did your body feel during the workout?',
      fields: [
        {
          name: 'leg_feel',
          type: 'buttons',
          label: 'Leg feel',
          options: ['Fresh', 'Normal', 'Heavy', 'Dead'],
          mapping: { 'Fresh': 'fresh', 'Normal': 'normal', 'Heavy': 'heavy', 'Dead': 'dead' },
        },
        {
          name: 'mental_focus',
          type: 'buttons',
          label: 'Mental focus',
          options: ['Very Low', 'Low', 'Normal', 'High', 'Locked In'],
          mapping: { 'Very Low': 'very_low', 'Low': 'low', 'Normal': 'normal', 'High': 'high', 'Locked In': 'locked_in' },
        },
      ],
    },
    {
      title: 'Pre-workout preparation',
      description: 'What did you do before training?',
      fields: [
        {
          name: 'intentional_pre_fuel',
          type: 'checkbox',
          label: 'Intentional pre-fuel',
        },
        ...(data.intentional_pre_fuel ? [{
          name: 'pre_fuel_carbs_grams',
          type: 'number' as const,
          label: 'Carbs (grams)',
          placeholder: 'e.g., 60',
        }] : []),
        {
          name: 'sleep_hours',
          type: 'number',
          label: 'Sleep duration (hours)',
          placeholder: 'e.g., 8',
        },
        {
          name: 'resting_hr_morning',
          type: 'number',
          label: 'Morning resting HR (bpm)',
          placeholder: 'e.g., 50',
        },
        {
          name: 'stress_level',
          type: 'select',
          label: 'Stress level',
          options: ['Low', 'Normal', 'High'],
        },
      ],
    },
  ];

  const steps: FormStep[] = isLongSession
    ? [
        ...baseSteps,
        {
          title: 'During-workout fueling',
          description: 'How did you fuel and hydrate?',
          fields: [
            {
              name: 'during_fuel_carbs',
              type: 'number',
              label: 'Carbs consumed (grams)',
              placeholder: 'e.g., 60',
            },
            {
              name: 'hydration',
              type: 'select',
              label: 'Hydration',
              options: ['Poor', 'Average', 'Good', 'Excellent'],
            },
            {
              name: 'electrolytes',
              type: 'checkbox',
              label: 'Consumed electrolytes',
            },
            {
              name: 'gi_discomfort',
              type: 'select',
              label: 'GI discomfort',
              options: ['None', 'Mild', 'Moderate', 'Severe'],
            },
          ],
        } as FormStep,
      ]
    : baseSteps;

  const currentStep = steps[step];

  const handleFieldChange = (fieldName: string, value: any) => {
    setData((prev) => ({ ...prev, [fieldName]: value }));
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
      await onComplete({
        workout_id: workoutId,
        ...data,
      });
      setData({});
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
        <p className="mb-6 text-sm text-zinc-400">{currentStep?.description}</p>

        <div className="space-y-4">
          {currentStep?.fields.map((field) => (
            <div key={field.name} className="flex flex-col gap-2">
              <label className="text-sm font-medium text-zinc-300">{field.label}</label>

              {field.type === 'rating' && (
                <div className="flex gap-2">
                  {(field as any).options.map((opt: number) => (
                    <button
                      key={opt}
                      onClick={() => handleFieldChange(field.name, opt)}
                      className={`flex-1 rounded px-3 py-2 text-center text-sm font-medium transition ${
                        data[field.name] === opt
                          ? 'bg-blue-500 text-white'
                          : 'bg-zinc-700 text-zinc-200 hover:bg-zinc-600'
                      }`}
                    >
                      {opt}
                    </button>
                  ))}
                </div>
              )}

              {field.type === 'buttons' && (
                <div className="flex flex-wrap gap-2">
                  {(field as any).options.map((opt: string) => (
                    <button
                      key={opt}
                      onClick={() => handleFieldChange(field.name, (field as any).mapping[opt])}
                      className={`rounded px-3 py-2 text-sm font-medium transition ${
                        data[field.name] === (field as any).mapping[opt]
                          ? 'bg-blue-500 text-white'
                          : 'bg-zinc-700 text-zinc-200 hover:bg-zinc-600'
                      }`}
                    >
                      {opt}
                    </button>
                  ))}
                </div>
              )}

              {field.type === 'number' && (
                <input
                  type="number"
                  placeholder={(field as any).placeholder}
                  value={data[field.name] ?? ''}
                  onChange={(e) => handleFieldChange(field.name, e.target.value ? parseFloat(e.target.value) : '')}
                  className="rounded border border-zinc-600 bg-zinc-800 px-3 py-2 text-white placeholder-zinc-500 focus:border-blue-500 focus:outline-none"
                />
              )}

              {field.type === 'select' && (
                <select
                  value={data[field.name] ?? ''}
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

              {field.type === 'checkbox' && (
                <input
                  type="checkbox"
                  checked={data[field.name] ?? false}
                  onChange={(e) => handleFieldChange(field.name, e.target.checked)}
                  className="h-4 w-4 rounded border-zinc-600 text-blue-500 focus:ring-blue-500"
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

# Performance OS

Version: 0.1

---

# Product Requirements Document

## 1. Mission

Performance OS helps endurance athletes understand why they perform the way they do.

It is not a training log, a coaching assistant, or a general wellness platform. It is a performance investigation platform designed to explain workout outcomes using evidence from the athlete's own history.

The core question the product exists to answer is:

> Why did today's workout unfold the way it did?

---

## 2. Problem Statement

Modern endurance athletes generate large amounts of data across Garmin, TrainingPeaks, WHOOP, Strava, sleep tracking, HRV tools, weight tracking, and other sources.

Despite this, athletes still struggle with simple but important questions after difficult workouts:

- Why did my legs become heavy after 9 km?
- Why did interval 11 break me?
- Why did my heart rate drift today?
- Why did I have stomach issues?
- Am I actually improving?

Existing products mainly visualize data. Performance OS investigates it.

---

## 3. Product Scope

### MVP Sports Support

The MVP is intentionally narrow and supports only:

- Running
- Cycling

Swimming, strength training, and other sports are explicitly out of scope for the MVP.

### MVP User Profile

The MVP is designed for an amateur endurance athlete who:

- trains 5–12 hours per week
- primarily runs and cycles
- uses Garmin devices
- records every workout
- performs structured sessions such as intervals, tempo, threshold, and long runs
- reviews workouts after important sessions
- wants to understand performance rather than simply record it

This athlete values:

- evidence over opinions
- historical comparisons over generic advice
- personal trends over population averages
- understanding why something happened

The athlete is willing to spend less than 10 seconds providing additional context if it materially improves an investigation.

---

## 4. Product Positioning

Performance OS is not:

- Garmin Connect
- TrainingPeaks
- WHOOP
- an AI coach
- a life tracking app

Performance OS is a Performance Investigation Platform.

Its purpose is to answer one question:

> Why?

Every feature should help answer that question.

---

## 5. Product Principles

### 5.1 Facts before opinions

The athlete should first see objective data. The platform should not immediately decide whether a workout was good or bad.

### 5.2 Investigate before answering

Every answer begins with evidence gathering. The system compares workouts, recovery, nutrition, and historical patterns before reaching conclusions.

### 5.3 Compare me against me

The primary comparison is always the athlete's own history. Population averages are secondary.

### 5.4 Evidence builds trust

Every conclusion should be explainable and supported by measurable evidence.

### 5.5 Every workout teaches the system something

Every investigation contributes to a growing understanding of how this athlete responds to training.

### 5.6 Structured workout principle

Performance OS must preserve the structure of every workout.

A workout is never reduced to a single average. If Garmin provides structured workout information, the platform preserves:

- Warm Up
- Work Intervals
- Recovery Intervals
- Cool Down
- Manual Laps
- Auto Laps

These become first-class concepts inside the platform.

Investigations must be able to analyze both the overall workout and individual workout segments.

Example athlete questions include:

- Why did interval 11 break me?
- Why was today's warm-up unusually hard?
- Compare today's intervals with the same session five months ago.

---

## 6. Data Collection Philosophy

Performance OS minimizes manual input.

There are only three tiers of data.

### Tier 1 — Passive Data

Collected automatically whenever possible.

Examples:

- Garmin activities
- Sleep
- HRV
- Weight
- Resting heart rate
- Workout feeling, if available from Garmin
- Weather

### Tier 2 — Investigation Context

Collected only when required to answer a specific question.

Examples:

- Was today's run fasted?
- Did you fuel during the workout?
- Were you feeling ill?

The platform should never ask unnecessary questions.

### Tier 3 — Reference Data

Rare, high-value inputs.

Examples:

- Blood tests
- Lactate tests
- Sweat tests
- VO₂max laboratory tests

### Data Reuse Principle

Collect data once. Reuse it forever.

If information has already been collected from Garmin or from a previous investigation, the platform should not ask the athlete for it again unless necessary.

---

## 7. MVP Goal

Help one athlete answer one question after every important workout:

> Why did this workout happen the way it did?

---

## 8. MVP Non-Goals

The following are intentionally excluded from the MVP:

- Swimming analysis
- Strength analysis
- AI-generated training plans
- Social features
- Coach dashboards
- Nutrition tracking
- Generic health tracking
- Multi-user support
- Marketplace functionality

These may be considered later, but they are not part of the MVP.

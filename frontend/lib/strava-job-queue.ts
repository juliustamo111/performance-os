type StravaJob = {
  activityId: string;
  queuedAt: number;
};

const queue: StravaJob[] = [];

export function enqueueStravaProcessing(activityId: string) {
  queue.push({ activityId, queuedAt: Date.now() });
}

export function getQueuedStravaJobs(): StravaJob[] {
  return [...queue];
}

export function drainQueuedStravaJobs() {
  const jobs = [...queue];
  queue.length = 0;
  return jobs;
}

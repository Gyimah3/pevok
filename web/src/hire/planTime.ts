/** Enough to think and type a real answer. A first guess, to be checked with real people. */
const ENOUGH = 5;

/** Minutes for one opening answer, as the server shares them out when a plan is approved. */
export const each = (minutes: number, questions: number, followUps: number) =>
  Math.min(60, Math.floor((minutes / questions - followUps) * 2) / 2);

/** A longer interview worth suggesting, or null when there is enough time already. */
export function better(minutes: number, questions: number, followUps: number): number | null {
  if (each(minutes, questions, followUps) >= ENOUGH) return null;
  return Math.ceil((questions * (ENOUGH + followUps)) / 5) * 5;
}

import type { IconName } from "../parts";

/** Our own questions, ready to use. Each has a version for every level of experience. */
interface Ready {
  about: string;
  /** For 0 to 1 year, 2 to 4 years, and 5 years or more. */
  text: [string, string, string];
  shows: string;
}

export interface Kind {
  name: string;
  icon: IconName;
  questions: Ready[];
}

const q = (about: string, a: string, b: string, c: string, shows: string): Ready => ({
  about,
  text: [a, b, c],
  shows,
});

export const KINDS: Kind[] = [
  {
    name: "Technical",
    icon: "list",
    questions: [
      q(
        "Problem solving",
        "Tell me about a bug you fixed. How did you find it?",
        "Describe a production problem you solved. How did you find the cause?",
        "Describe an outage you led the team through. What did you change so it could not return?",
        "Searches step by step, and shows their own part",
      ),
      q(
        "Building things well",
        "Walk me through something you built, from the idea to people using it.",
        "Tell me about a part of a system you owned. What would you build differently now?",
        "Tell me about a design you chose that others disagreed with. How did it turn out?",
        "Real choices, with what each one cost",
      ),
      q(
        "Working safely",
        "How do you check your code before someone else sees it?",
        "How do you change code that many people depend on?",
        "How did you make releases safer for a whole team?",
        "A habit they really use, with an example",
      ),
    ],
  },
  {
    name: "Past behaviour",
    icon: "people",
    questions: [
      q(
        "Teamwork",
        "Tell me about a group project where someone did not do their part.",
        "Tell me about a disagreement with a teammate. What happened next?",
        "Tell me about two people on your team who could not work together. What did you do?",
        "Fair to both sides, and says how it ended",
      ),
      q(
        "Learning",
        "Tell me about feedback that was hard to hear.",
        "Tell me about a mistake at work that changed how you do things.",
        "Tell me about a big decision you got wrong. What did it cost?",
        "Owns it, and shows what changed",
      ),
      q(
        "Under pressure",
        "Tell me about a time you had too much to do.",
        "Tell me about two deadlines that clashed. What did you drop?",
        "Tell me about saying no to something important.",
        "A clear choice, with a reason",
      ),
    ],
  },
  {
    name: "First screening",
    icon: "clock",
    questions: [
      q(
        "Interest",
        "What about this job made you apply?",
        "Which part of this job is closest to what you do now?",
        "What would you need to see here to leave your current job?",
        "Specific to this job, not any job",
      ),
      q(
        "Experience",
        "Which class, job or project prepared you most for this?",
        "What did you own in your last job, from start to finish?",
        "What is the largest thing you have been responsible for?",
        "Names the work and their own part",
      ),
      q(
        "Being clear",
        "Explain something you know well to someone who does not.",
        "Explain your last project to someone outside your field.",
        "Explain a hard decision to people who lost out from it.",
        "Short, plain and in order",
      ),
    ],
  },
  {
    name: "Case study",
    icon: "aim",
    questions: [
      q(
        "Breaking it down",
        "A shop sells less this month than last. What would you look at first?",
        "Sales fell 15% in three months. How would you find out why?",
        "Sales fell 15% and two managers blame each other. How do you find the truth?",
        "Looks for facts before answers",
      ),
      q(
        "Choosing",
        "You can fix one of three problems this week. How do you pick?",
        "You have half the budget you asked for. What goes first?",
        "Which profitable thing would you stop doing, and why?",
        "Says what they give up",
      ),
      q(
        "Checking it worked",
        "How would you know your idea helped?",
        "What would you measure, and when would you stop?",
        "What result would prove you wrong?",
        "A number and a date",
      ),
    ],
  },
  {
    name: "Customer facing",
    icon: "chat",
    questions: [
      q(
        "Calming people",
        "Someone is angry about something you did not do. What do you say?",
        "Tell me about the angriest customer you helped. What did you do first?",
        "Tell me about a customer you nearly lost. How did you keep them?",
        "Listens first, then acts",
      ),
      q(
        "Being honest",
        "A customer asks something you do not know. What do you do?",
        "Tell me about giving a customer bad news.",
        "Tell me about a customer you had to say no to.",
        "Truthful, and offers a next step",
      ),
      q(
        "Deciding what comes first",
        "Three people need you at once. Who comes first?",
        "How do you order a full queue of requests?",
        "How did you make a slow support team faster?",
        "A rule they can explain",
      ),
    ],
  },
  {
    name: "Leading people",
    icon: "user",
    questions: [
      q(
        "Helping others grow",
        "Tell me about something you taught someone.",
        "Tell me about someone who got better because of you.",
        "Tell me about someone you promoted, and someone you did not.",
        "What changed for the other person",
      ),
      q(
        "Hard talks",
        "Tell me about telling a friend something they did not want to hear.",
        "Tell me about giving a teammate difficult feedback.",
        "Tell me about letting someone go, or nearly doing it.",
        "Kind, direct and early",
      ),
      q(
        "Direction",
        "Tell me about a time people followed your idea.",
        "How do you get people to agree when you are not in charge?",
        "Tell me about changing where a team was going.",
        "Brings people along, not only orders",
      ),
    ],
  },
];

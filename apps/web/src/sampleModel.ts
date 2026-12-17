export const terms = ["Spring 2027", "Summer 2027", "Fall 2027", "Spring 2028"];
export function termName(term: number | null) {
  return term === null ? "No finish" : terms[term];
}
export function changes(
  a: { course: string; term: number }[],
  b: { course: string; term: number }[],
) {
  const original = new Map(a.map((x) => [x.course, x.term]));
  return b
    .filter((x) => original.get(x.course) !== x.term)
    .map((x) => x.course);
}

// Orange is always the fastest route, and blue is the chosen alternative.
export const colorOf = (i: number, chosen: number) => (i === 0 ? "#f47230" : i === chosen ? "#257de0" : "#8d8d88");

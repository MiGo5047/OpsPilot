const money = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
const compactMoney = new Intl.NumberFormat("en-US", {
  style: "currency",
  currency: "USD",
  notation: "compact",
  maximumFractionDigits: 1,
});
const num = new Intl.NumberFormat("en-US");
const dateTime = new Intl.DateTimeFormat("en-US", { dateStyle: "medium", timeStyle: "short" });

export const fmtMoney = (v: string | number) => money.format(Number(v));
export const fmtMoneyCompact = (v: string | number) => compactMoney.format(Number(v));
export const fmtNum = (v: number) => num.format(v);
export const fmtDateTime = (v: string) => dateTime.format(new Date(v));

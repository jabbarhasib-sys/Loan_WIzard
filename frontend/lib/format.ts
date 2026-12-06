const rupees = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR" });

/** Display only. The exact decimal string stays in the API payload. */
export const formatRupees = (amount: string): string => rupees.format(Number(amount));

export const formatMonths = (months: number): string =>
  `${months} ${months === 1 ? "month" : "months"}`;

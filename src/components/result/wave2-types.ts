export function extractHost(url: string): string {
  try {
    return new URL(url).hostname.toLowerCase().replace(/^www\./i, "");
  } catch {
    return (
      url
        .trim()
        .toLowerCase()
        .replace(/^https?:\/\//i, "")
        .split("/")[0]
        ?.replace(/:\d+$/, "")
        .replace(/^www\./i, "") || "situs"
    );
  }
}

"use client";

import { useEffect, useState } from "react";

type Photo = { url: string; page: string };
const cache = new Map<string, Photo>();

export default function JourneyCoverPhoto({ destination, country }: { destination: string; country?: string | null }) {
  const [photo, setPhoto] = useState<Photo | null>(null);
  useEffect(() => {
    const key = `${destination} ${country ?? ""}`.trim();
    setPhoto(null);
    if (!destination) return;
    const cached = cache.get(key);
    if (cached) { setPhoto(cached); return; }
    const controller = new AbortController();
    const params = new URLSearchParams({ action: "query", generator: "search", gsrsearch: key, gsrnamespace: "0", gsrlimit: "1", prop: "pageimages|info", inprop: "url", piprop: "thumbnail", pithumbsize: "800", format: "json", origin: "*" });
    fetch(`https://en.wikipedia.org/w/api.php?${params}`, { signal: controller.signal })
      .then(response => response.ok ? response.json() : null)
      .then(data => {
        const page = Object.values(data?.query?.pages ?? {})[0] as { thumbnail?: { source: string }; fullurl?: string } | undefined;
        if (!controller.signal.aborted && page?.thumbnail?.source && page.fullurl) {
          const result = { url: page.thumbnail.source, page: page.fullurl };
          cache.set(key, result);
          setPhoto(result);
        }
      }).catch(() => {});
    return () => controller.abort();
  }, [destination, country]);
  if (!photo) return null;
  return <><img className="dashboard-cover-photo" src={photo.url} alt="" loading="lazy" onError={() => setPhoto(null)} /><a className="dashboard-cover-credit" href={photo.page} target="_blank" rel="noreferrer">Image source · Wikipedia ↗</a></>;
}

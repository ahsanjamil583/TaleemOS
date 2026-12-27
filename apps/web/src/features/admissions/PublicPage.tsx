import { useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import type { FormConfig, PublicSite } from "../../generated/schema";
import { ApiHttpError } from "../auth/api";
import { Apply } from "./Applications";
import { read } from "./api";
import { SchoolSite } from "./SchoolSite";
import { ContactForm } from "./Website";

export function PublicPage({ slug }: { slug: string }) {
  const valid = /^[a-zA-Z0-9_-]+$/.test(slug);
  const base = "/public/" + encodeURIComponent(slug);
  const site = useQuery({ queryKey: ["site", slug], queryFn: read<PublicSite>(base), enabled: valid });
  // Same key as the application form below, so the settings are fetched once.
  const form = useQuery({
    queryKey: ["admissions", undefined, base + "/form"],
    queryFn: read<FormConfig>(base + "/form"),
    enabled: Boolean(site.data),
  });

  const name = site.data?.name;
  useEffect(() => {
    if (!name) return;
    const before = document.title;
    document.title = name;
    return () => {
      document.title = before;
    };
  }, [name]);

  if (site.data)
    return (
      <SchoolSite
        {...site.data}
        form={form.data?.definition}
        apply={<Apply base={base} />}
        enquire={<ContactForm base={base} />}
      />
    );
  if (valid && site.isLoading)
    return (
      <main className="site site-message">
        <p role="status">Opening the school website…</p>
      </main>
    );
  const missing = !valid || (site.error instanceof ApiHttpError && site.error.status === 404);
  return (
    <main className="site site-message">
      <h1>{missing ? "This school page is not available" : "The page could not be loaded"}</h1>
      <p>
        {missing
          ? "Check the address, or ask the school whether its website is published yet."
          : "Check your internet connection and try again."}
      </p>
      {missing ? null : (
        <button type="button" className="site-button" onClick={() => void site.refetch()}>
          Try again
        </button>
      )}
    </main>
  );
}

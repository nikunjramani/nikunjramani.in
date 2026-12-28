import { Container, textLink } from "@/site/components/spec";
import type { SiteConfig } from "@/generated/types";

/** The banner above the nav, set in the admin's site settings. */
export function Announcement({ announcement }: { announcement: SiteConfig["announcement"] }) {
  if (!announcement?.enabled || !announcement.message) return null;

  return (
    <aside aria-label="Announcement" className="border-b border-border bg-surface">
      <Container className="py-2.5 text-sm text-pretty">
        {announcement.url ? (
          <a href={announcement.url} className={textLink}>
            {announcement.message}
          </a>
        ) : (
          announcement.message
        )}
      </Container>
    </aside>
  );
}

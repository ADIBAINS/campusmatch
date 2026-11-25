import { ArrowUpRight } from "lucide-react";
import { AppShell } from "../app-shell";

const programmes = [
  ["Japan–India recruiting portal", "https://www.jipte.go.jp/en/ind-local/recruiting/"],
  ["JETRO employer directory", "https://www.jetro.go.jp/en/hrportal/company.html"],
  ["Mercari relocation support", "https://careers.mercari.com/en/work-in-japan/"],
  ["Mercari student and graduate hiring", "https://careers.mercari.com/en/new-graduates/"],
  ["Rakuten graduate engineering", "https://global.rakuten.com/corp/careers/graduates/recruit_engineer/"],
];

export default function ProgrammesPage() {
  return <AppShell>
    <main className="standard-page">
      <header className="page-heading">
        <h1>Hiring programmes</h1>
        <p>External resources. These links are not CampusMatch listings and are not included in search result counts.</p>
      </header>
      <section className="standard-panel" aria-label="External hiring programmes">
        <ul className="external-links">{programmes.map(([label, href]) => <li key={href}>
          <a href={href} target="_blank" rel="noopener noreferrer">{label}<ArrowUpRight size={16}/><span className="sr-only">(external site)</span></a>
        </li>)}</ul>
      </section>
    </main>
  </AppShell>;
}

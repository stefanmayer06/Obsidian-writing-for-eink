// A stand-in for arXiv (search API, abstract pages, PDFs) and Hugging Face Papers (most popular papers).
//
//   GET  /api/query?search_query=…|id_list=…   arXiv's Atom feed (two papers to find)
//   GET  /daily_papers?p=N                     Hugging Face's daily papers: 20, then 3, then none
//   GET  /pdf/<id>                             a 3-page PDF ("Paper page 1" …)
//   GET  /__requests                           every request so far (path + query), for the tests
//   POST /__reset                              forget them
import http from "http";
import { PDFDocument, StandardFonts } from "pdf-lib";

const PORT = Number(process.env.PORT ?? 18769);
const BASE = `http://127.0.0.1:${PORT}`;
let requests = [];

const doc = await PDFDocument.create();
const font = await doc.embedFont(StandardFonts.Helvetica);
for (let i = 1; i <= 3; i++) doc.addPage([612, 792]).drawText(`Paper page ${i}`, { x: 60, y: 700, size: 28, font });
const pdf = Buffer.from(await doc.save());

const xml = (t) => t.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
const SEARCH_RESULTS = [
  { id: "2401.00001v2", title: "Attention Is All You Need: Again", authors: ["Ada Lovelace", "Alan Turing", "Grace Hopper", "Edsger Dijkstra"], summary: "We revisit attention for <e-ink> tablets. ".repeat(12) },
  { id: "2401.00002v1", title: "Handwriting on Paper", authors: ["Donald Knuth"], summary: "A short abstract." },
];

function atom(entries, total) {
  const entry = (p) => `<entry>
    <id>http://arxiv.org/abs/${p.id}</id>
    <title>${xml(p.title)}</title>
    <link href="${BASE}/abs/${p.id}" rel="alternate" type="text/html"/>
    <link href="${BASE}/pdf/${p.id}" rel="related" type="application/pdf" title="pdf"/>
    <summary>${xml(p.summary)}</summary>
    <category term="cs.LG" scheme="http://arxiv.org/schemas/atom"/>
    <published>2024-01-02T00:00:00Z</published>
    <arxiv:primary_category term="cs.LG"/>
    ${p.authors.map((a) => `<author><name>${xml(a)}</name></author>`).join("")}
  </entry>`;
  return `<?xml version='1.0' encoding='UTF-8'?>
<feed xmlns:opensearch="http://a9.com/-/spec/opensearch/1.1/" xmlns:arxiv="http://arxiv.org/schemas/atom" xmlns="http://www.w3.org/2005/Atom">
  <opensearch:totalResults>${total}</opensearch:totalResults>
  ${entries.map(entry).join("\n")}
</feed>`;
}

http
  .createServer((req, res) => {
    const url = new URL(req.url, BASE);
    if (url.pathname === "/__requests") {
      res.writeHead(200, { "content-type": "application/json" });
      return res.end(JSON.stringify(requests));
    }
    if (url.pathname === "/__reset") {
      requests = [];
      res.writeHead(200);
      return res.end("ok");
    }
    requests.push(url.pathname + url.search);
    if (url.pathname === "/api/query") {
      const id = url.searchParams.get("id_list");
      const entries = id ? SEARCH_RESULTS.filter((p) => p.id.startsWith(id)) : SEARCH_RESULTS;
      res.writeHead(200, { "content-type": "application/atom+xml" });
      res.end(atom(entries, entries.length));
    } else if (url.pathname === "/daily_papers") {
      const p = Number(url.searchParams.get("p") ?? 0);
      const n = p === 0 ? 20 : p === 1 ? 3 : 0;
      const items = Array.from({ length: n }, (_, i) => {
        const k = p * 20 + i + 1;
        return { paper: { id: `2610.${10000 + k}`, title: `Popular paper ${k}`, summary: `Why paper ${k} is popular. `.repeat(10), authors: [{ name: "Ada Lovelace" }, { name: "Alan Turing" }], publishedAt: "2026-10-20T00:00:00.000Z", upvotes: 300 - k } };
      });
      res.writeHead(200, { "content-type": "application/json" });
      res.end(JSON.stringify(items));
    } else if (url.pathname.startsWith("/pdf/")) {
      res.writeHead(200, { "content-type": "application/pdf" });
      res.end(pdf);
    } else {
      res.writeHead(404);
      res.end("not found");
    }
  })
  .listen(PORT, "127.0.0.1", () => console.log(`mock papers on ${BASE}`));

import { notFound } from "next/navigation";
import { Markdown } from "@/components/markdown";
import { DOCS, readDoc } from "@/lib/docs";

export function generateStaticParams() {
  return DOCS.map((d) => ({ slug: d.slug }));
}

export async function generateMetadata({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  return { title: DOCS.find((d) => d.slug === slug)?.title ?? "Docs" };
}

export default async function DocPage({ params }: { params: Promise<{ slug: string }> }) {
  const { slug } = await params;
  const source = await readDoc(slug);
  if (source === null) notFound();
  return <Markdown source={source} />;
}

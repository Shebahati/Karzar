import type { Metadata } from "next";
import { dehydrate, HydrationBoundary } from "@tanstack/react-query";
import { catalogKeys } from "@/features/catalog/keys";
import { getQueryClient } from "@/lib/get-query-client";
import { ArticleView } from "@/components/blog/article-view";
import { rejectUnlessEntityNotFound } from "@/lib/entity-lookup";
import { getSiteUrl } from "@/lib/site-url";
import { catalogService } from "@/services/catalog";
import { extractArticleSeo, type BlogPost } from "@/types/content";

type Props = { params: Promise<{ slug: string }> };

const SITE = getSiteUrl();

async function resolveArticle(slug: string): Promise<BlogPost> {
  return catalogService.getArticle(slug);
}

export async function generateMetadata({ params }: Props): Promise<Metadata> {
  const { slug } = await params;
  let article: BlogPost;
  try {
    article = await resolveArticle(slug);
  } catch (error) {
    rejectUnlessEntityNotFound(error);
  }

  const { seoTitle, seoDescription } = extractArticleSeo(article);
  const description = seoDescription.slice(0, 160) || article.title;
  const canonical = `/blog/${slug}`;
  return {
    title: { absolute: seoTitle },
    description,
    openGraph: {
      type: "article",
      title: seoTitle,
      description,
      url: `${SITE}${canonical}`,
      images: article.cover_image
        ? [{ url: article.cover_image, alt: article.title }]
        : undefined,
      publishedTime: article.published_at,
      authors: [article.author],
      tags: article.tags,
      locale: "fa_IR",
      siteName: "کارزار",
    },
    twitter: {
      card: "summary_large_image",
      title: seoTitle,
      description,
      images: article.cover_image ? [article.cover_image] : undefined,
    },
    alternates: { canonical },
    keywords: article.tags,
  };
}

export default async function ArticlePage({ params }: Props) {
  const { slug } = await params;

  let article: BlogPost;
  try {
    article = await resolveArticle(slug);
  } catch (error) {
    rejectUnlessEntityNotFound(error);
  }

  // Seed the exact key used by useArticle() so the first server HTML includes
  // the article heading and body instead of only a client loading skeleton.
  const queryClient = getQueryClient();
  queryClient.setQueryData(catalogKeys.article(slug), article);

  const { seoTitle, seoDescription, faqItems } = extractArticleSeo(article);
  const url = `${SITE}/blog/${slug}`;

  const graph: Record<string, unknown>[] = [
    {
      "@type": "Article",
      "@id": `${url}#article`,
      headline: article.title,
      name: seoTitle,
      description: seoDescription,
      image: article.cover_image ? [article.cover_image] : undefined,
      datePublished: article.published_at,
      author: { "@type": "Organization", name: article.author },
      publisher: {
        "@type": "Organization",
        name: "کارزار",
        url: SITE,
      },
      mainEntityOfPage: url,
      inLanguage: "fa-IR",
      keywords: article.tags?.join(", "),
    },
    {
      "@type": "BreadcrumbList",
      itemListElement: [
        { "@type": "ListItem", position: 1, name: "خانه", item: SITE },
        { "@type": "ListItem", position: 2, name: "مجله کارزار", item: `${SITE}/blog` },
        { "@type": "ListItem", position: 3, name: article.title, item: url },
      ],
    },
  ];

  if (faqItems.length) {
    graph.push({
      "@type": "FAQPage",
      "@id": `${url}#faq`,
      mainEntity: faqItems.map((item) => ({
        "@type": "Question",
        name: item.question,
        acceptedAnswer: { "@type": "Answer", text: item.answer },
      })),
    });
  }

  const jsonLd = { "@context": "https://schema.org", "@graph": graph };

  return (
    <>
      <script
        type="application/ld+json"
        dangerouslySetInnerHTML={{ __html: JSON.stringify(jsonLd) }}
      />
      <HydrationBoundary state={dehydrate(queryClient)}>
        <ArticleView slug={slug} />
      </HydrationBoundary>
    </>
  );
}

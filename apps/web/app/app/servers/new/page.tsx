"use client";

import { useRouter } from "next/navigation";
import { ServerForm } from "@/components/server-form";
import { PageHeader } from "@/components/ui/primitives";
import { apiSend } from "@/lib/api";
import type { ServerRow } from "@/lib/types";

export default function NewServerPage() {
  const router = useRouter();
  return (
    <>
      <PageHeader title="Import configuration" description="Credential values found in the configuration move to the local secret store on this machine. The registry keeps only references." crumbs={[{ href: "/app/servers", label: "Servers" }]} />
      <ServerForm
        submitLabel="Save server"
        onSubmit={async (body) => {
          const res = await apiSend<ServerRow>("POST", "/servers", body);
          router.push(`/app/servers/${res.data.id}`);
        }}
      />
    </>
  );
}

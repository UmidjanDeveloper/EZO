import { ChatView } from "@/components/chat/ChatView";

export default async function HomePage({ searchParams }: { searchParams: Promise<{ project?: string; ask?: string }> }) {
  const { project, ask } = await searchParams;
  return <ChatView key={project ?? "home"} projectId={project} ask={ask?.slice(0, 600)} />;
}

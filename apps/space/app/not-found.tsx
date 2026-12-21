import { EmptyStateDetailed } from "@plane/blocks/empty-state";

function NotFound() {
  return (
    <div className="h-screen w-screen bg-surface-1 p-4">
      <EmptyStateDetailed
        align="center"
        assetKey="error-404"
        assetClassName="size-40"
        title="That didn't work"
        description="Check the URL you are entering in the browser's address bar and try again."
      />
    </div>
  );
}

export default NotFound;

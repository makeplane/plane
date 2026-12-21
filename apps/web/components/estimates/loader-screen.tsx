import { Loader } from "@plane/blocks/skeleton";

export function EstimateLoaderScreen() {
  return (
    <Loader className="mt-5 space-y-5">
      <Loader.Item height="40px" />
      <Loader.Item height="40px" />
      <Loader.Item height="40px" />
      <Loader.Item height="40px" />
    </Loader>
  );
}

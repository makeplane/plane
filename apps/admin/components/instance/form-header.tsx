export function FormHeader({ heading, subHeading }: { heading: string; subHeading: string }) {
  return (
    <div className="flex flex-col gap-1">
      <span className="text-h4-semibold leading-7 text-primary">{heading}</span>
      <span className="text-body-md-semibold leading-7 text-placeholder">{subHeading}</span>
    </div>
  );
}

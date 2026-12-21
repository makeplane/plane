import { observer } from "mobx-react";
import { Outlet } from "react-router";

function AutomationsListLayout() {
  return <Outlet />;
}

export default observer(AutomationsListLayout);

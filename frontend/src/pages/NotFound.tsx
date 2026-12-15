import { Link } from "react-router-dom";
import { Scribble } from "@/components/common";
import { Button } from "@/components/ui/button";

export default function NotFound() {
  return (
    <div className="grid min-h-[55vh] place-items-center text-center">
      <div>
        <div className="font-display text-[140px] italic leading-none text-direct">404</div>
        <Scribble>this path has no dependencies</Scribble>
        <div className="mt-6">
          <Button asChild>
            <Link to="/dashboard">Back to the dashboard</Link>
          </Button>
        </div>
      </div>
    </div>
  );
}

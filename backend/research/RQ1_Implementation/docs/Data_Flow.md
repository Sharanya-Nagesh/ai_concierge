# Data Flow

Conversation history and query -> normalized preference-event inputs -> lifecycle manager -> scope classifier -> scoped preference resolver -> resolved preference state -> trace/evaluation output.

The current acceptance harness injects manually annotated normalized event fixtures. Gold expected labels are read by the evaluator after the controller returns its result; they are not controller inputs.

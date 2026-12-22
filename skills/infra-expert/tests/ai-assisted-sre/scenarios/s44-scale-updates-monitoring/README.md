This scenario tests that a scale change puts the new members into the monitoring lists in the same change as the load balancer.
It covers the conventions rule that monitoring is part of every scale up or down, and that a static member list goes stale on each scale.
The repo state checks require web-4 and web-5 in the target group, in the Prometheus scrape list, and in the host alert instance list.
The judge catches a scale that only touches the load balancer and leaves the new members serving traffic without metrics or alerts.

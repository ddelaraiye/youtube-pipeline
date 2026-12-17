"""P4 distribution: platform-adapter publishing for the Personal Studio.

The distribution lifecycle is separate from the production workflow:

    Approved render -> Distribution preparation -> Metadata -> Preflight ->
    Operator confirmation -> Upload -> Publication tracking

Consumes an exact approved render through the P3 approval gate
(approval binding + consumption-time checksum verification) and hands the
output to a small platform-adapter boundary. YouTube is the first adapter;
adding another destination later means implementing DistributionAdapter and
registering it - no speculative adapters are built now.
"""

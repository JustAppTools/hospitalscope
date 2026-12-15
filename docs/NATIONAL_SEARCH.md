# Pilot discovery

The overview searches the compact state and county-equivalent name and GEOID index locally. It retains official names and text identifiers. The Population Explorer loads census tracts only for the chosen county or parish.

Provider search can target one state or all three pilot states. The browser fetches the compact provider indexes only after an explicit action. Lookup accepts names, exact CCNs, and source-reported cities. Results retain report source and state, and links retain both the state and CCN. Neither lookup needs detailed histories. Historical POS evidence remains visible alongside current observations through the Provider Explorer's filters.

The search indexes occupy 146,825 bytes for Texas, 32,685 bytes for Oklahoma and 50,784 bytes for Louisiana. At about 70 bytes per observation, a 20,000-row index would occupy roughly 1.4 MB before compression. Reassess the need for region or identifier-prefix shards against actual nationwide release counts and search traffic. [Cross-state validation](CROSS_STATE_VALIDATION.md)

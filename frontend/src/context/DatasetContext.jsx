import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { datasetsApi } from "../api/client";
import { useAuth } from "./AuthContext";

const DatasetContext = createContext(null);

export function DatasetProvider({ children }) {
  const { user } = useAuth();
  const [datasets, setDatasets] = useState([]);
  const [selectedDatasetId, setSelectedDatasetId] = useState("");
  const [selectedVersionId, setSelectedVersionId] = useState("");
  const [versions, setVersions] = useState([]);
  const [loadingDatasets, setLoadingDatasets] = useState(false);

  const refreshDatasets = useCallback(async (preferredDatasetId = null, preferredVersionId = null) => {
    if (!user) {
      setDatasets([]);
      setSelectedDatasetId("");
      setSelectedVersionId("");
      setVersions([]);
      return;
    }
    setLoadingDatasets(true);
    try {
      const res = await datasetsApi.list({ archived: "false" });
      const items = res.data.results || res.data || [];
      setDatasets(items);

      const targetDsId =
        preferredDatasetId ||
        (items.some((d) => d.id === selectedDatasetId) ? selectedDatasetId : items[0]?.id || "");
      setSelectedDatasetId(targetDsId);

      if (targetDsId) {
        const verRes = await datasetsApi.listVersions(targetDsId);
        const verList = verRes.data.results || verRes.data || [];
        setVersions(verList);
        const targetVerId =
          preferredVersionId ||
          (verList.some((v) => v.id === selectedVersionId) ? selectedVersionId : verList[0]?.id || "");
        setSelectedVersionId(targetVerId);
      } else {
        setVersions([]);
        setSelectedVersionId("");
      }
    } catch {
      // handled in UI views
    } finally {
      setLoadingDatasets(false);
    }
  }, [user, selectedDatasetId, selectedVersionId]);

  useEffect(() => {
    if (user) {
      refreshDatasets();
    } else {
      setDatasets([]);
      setSelectedDatasetId("");
      setSelectedVersionId("");
      setVersions([]);
    }
  }, [user]);

  const selectDataset = useCallback(async (datasetId, preferredVersionId = null) => {
    setSelectedDatasetId(datasetId);
    if (!datasetId) {
      setVersions([]);
      setSelectedVersionId("");
      return;
    }
    try {
      const verRes = await datasetsApi.listVersions(datasetId);
      const verList = verRes.data.results || verRes.data || [];
      setVersions(verList);
      setSelectedVersionId(preferredVersionId || verList[0]?.id || "");
    } catch {
      setVersions([]);
      setSelectedVersionId("");
    }
  }, []);

  const selectedDataset = datasets.find((d) => d.id === selectedDatasetId) || null;
  const selectedVersion = versions.find((v) => v.id === selectedVersionId) || null;

  return (
    <DatasetContext.Provider
      value={{
        datasets,
        versions,
        selectedDatasetId,
        selectedVersionId,
        selectedDataset,
        selectedVersion,
        loadingDatasets,
        selectDataset,
        setSelectedVersionId,
        refreshDatasets,
      }}
    >
      {children}
    </DatasetContext.Provider>
  );
}

export function useDatasetContext() {
  const ctx = useContext(DatasetContext);
  if (!ctx) throw new Error("useDatasetContext must be used inside DatasetProvider");
  return ctx;
}

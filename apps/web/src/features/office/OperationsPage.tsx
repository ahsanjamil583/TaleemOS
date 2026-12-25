import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { fetchMe } from "../auth/api";
import {
  assignTransportRider,
  checkInVisitor,
  checkOutVisitor,
  createLibraryCopy,
  createLibraryTitle,
  createPickupGrant,
  createSchoolAsset,
  createStockItem,
  createStockTransfer,
  createTransportRoute,
  issueLibraryLoan,
  listLibraryCopies,
  listSchoolAssets,
  listStockItems,
  listStudents,
  listTimetableRooms,
  listTransportRoutes,
  listVisitors,
  recordAssetMaintenance,
  recordPickupHandover,
  returnLibraryLoan,
} from "./api";

export function OperationsPage() {
  const queryClient = useQueryClient();
  const meQuery = useQuery({ queryKey: ["auth", "me"], queryFn: fetchMe });
  const schoolId = meQuery.data?.active_school_id ?? null;

  const [banner, setBanner] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Library state
  const [bookTitle, setBookTitle] = useState("");
  const [bookAuthor, setBookAuthor] = useState("");
  const [lastTitleId, setLastTitleId] = useState("");
  const [barcode, setBarcode] = useState("");
  const [loanCopyId, setLoanCopyId] = useState("");
  const [loanStudentId, setLoanStudentId] = useState("");
  const [returnLoanId, setReturnLoanId] = useState("");

  // Stock & Assets state
  const [stockCategory, setStockCategory] = useState("stationery");
  const [stockName, setStockName] = useState("");
  const [stockRoomId, setStockRoomId] = useState("");
  const [stockQty, setStockQty] = useState("10");
  const [transferItemId, setTransferItemId] = useState("");
  const [transferToRoomId, setTransferToRoomId] = useState("");
  const [assetTag, setAssetTag] = useState("");
  const [assetName, setAssetName] = useState("");
  const [maintAssetId, setMaintAssetId] = useState("");
  const [maintIssue, setMaintIssue] = useState("");

  // Transport, Pickup, Visitors state
  const [routeName, setRouteName] = useState("");
  const [vehicleNo, setVehicleNo] = useState("");
  const [driverName, setDriverName] = useState("");
  const [riderRouteId, setRiderRouteId] = useState("");
  const [riderStudentId, setRiderStudentId] = useState("");
  const [riderStop, setRiderStop] = useState("");
  const [pickupStudentId, setPickupStudentId] = useState("");
  const [pickupPerson, setPickupPerson] = useState("");
  const [pickupRel, setPickupRel] = useState("Uncle");
  const [handoverGrantId, setHandoverGrantId] = useState("");
  const [visitorName, setVisitorName] = useState("");
  const [visitorPurpose, setVisitorPurpose] = useState("");

  const copiesQuery = useQuery({
    queryKey: ["operations", "library", schoolId],
    queryFn: () => listLibraryCopies(schoolId!),
    enabled: Boolean(schoolId),
  });
  const stockQuery = useQuery({
    queryKey: ["operations", "stock", schoolId],
    queryFn: () => listStockItems(schoolId!),
    enabled: Boolean(schoolId),
  });
  const assetsQuery = useQuery({
    queryKey: ["operations", "assets", schoolId],
    queryFn: () => listSchoolAssets(schoolId!),
    enabled: Boolean(schoolId),
  });
  const routesQuery = useQuery({
    queryKey: ["operations", "routes", schoolId],
    queryFn: () => listTransportRoutes(schoolId!),
    enabled: Boolean(schoolId),
  });
  const visitorsQuery = useQuery({
    queryKey: ["operations", "visitors", schoolId],
    queryFn: () => listVisitors(schoolId!),
    enabled: Boolean(schoolId),
  });
  const studentsQuery = useQuery({
    queryKey: ["office", "students", schoolId],
    queryFn: () => listStudents(schoolId!),
    enabled: Boolean(schoolId),
  });
  const roomsQuery = useQuery({
    queryKey: ["timetable", "rooms", schoolId],
    queryFn: () => listTimetableRooms(schoolId!),
    enabled: Boolean(schoolId),
  });

  const onOk = (msg: string) => {
    setError(null);
    setBanner(msg);
  };
  const onErr = (err: unknown) => {
    setBanner(null);
    setError(err instanceof Error ? err.message : "Operation failed");
  };

  const titleMut = useMutation({
    mutationFn: () => createLibraryTitle(schoolId!, { title: bookTitle, author: bookAuthor }),
    onSuccess: (t) => {
      setLastTitleId(t.id);
      setBookTitle("");
      setBookAuthor("");
      onOk(`Book title "${t.title}" created.`);
    },
    onError: onErr,
  });

  const copyMut = useMutation({
    mutationFn: () => createLibraryCopy(schoolId!, { title_id: lastTitleId, barcode }),
    onSuccess: (c) => {
      setBarcode("");
      setLoanCopyId(c.id);
      onOk(`Library copy ${c.barcode} added.`);
      void queryClient.invalidateQueries({ queryKey: ["operations", "library", schoolId] });
    },
    onError: onErr,
  });

  const loanMut = useMutation({
    mutationFn: () =>
      issueLibraryLoan(schoolId!, {
        copy_id: loanCopyId,
        borrower_type: "student",
        borrower_id: loanStudentId,
        due_on: new Date(Date.now() + 7 * 86400_000).toISOString().slice(0, 10),
      }),
    onSuccess: (l) => {
      setReturnLoanId(l.id);
      onOk(`Loan issued (ID: ${l.id}).`);
      void queryClient.invalidateQueries({ queryKey: ["operations", "library", schoolId] });
    },
    onError: onErr,
  });

  const returnMut = useMutation({
    mutationFn: () => returnLibraryLoan(schoolId!, returnLoanId),
    onSuccess: () => {
      setReturnLoanId("");
      onOk("Book copy returned.");
      void queryClient.invalidateQueries({ queryKey: ["operations", "library", schoolId] });
    },
    onError: onErr,
  });

  const stockMut = useMutation({
    mutationFn: () =>
      createStockItem(schoolId!, {
        category: stockCategory,
        name: stockName,
        room_id: stockRoomId,
        initial_quantity: Number(stockQty),
      }),
    onSuccess: (s) => {
      setStockName("");
      setTransferItemId(s.id);
      onOk("Stock item registered.");
      void queryClient.invalidateQueries({ queryKey: ["operations", "stock", schoolId] });
    },
    onError: onErr,
  });

  const transferMut = useMutation({
    mutationFn: () =>
      createStockTransfer(schoolId!, {
        item_id: transferItemId,
        from_room_id: stockRoomId,
        to_room_id: transferToRoomId,
        quantity: 1,
        reason: "Room reallocation",
      }),
    onSuccess: () => {
      onOk("Stock moved between rooms.");
      void queryClient.invalidateQueries({ queryKey: ["operations", "stock", schoolId] });
    },
    onError: onErr,
  });

  const assetMut = useMutation({
    mutationFn: () => createSchoolAsset(schoolId!, { asset_tag: assetTag, name: assetName }),
    onSuccess: (a) => {
      setAssetTag("");
      setAssetName("");
      setMaintAssetId(a.id);
      onOk("Asset registered.");
      void queryClient.invalidateQueries({ queryKey: ["operations", "assets", schoolId] });
    },
    onError: onErr,
  });

  const maintMut = useMutation({
    mutationFn: () =>
      recordAssetMaintenance(schoolId!, maintAssetId, { issue: maintIssue, cost_paisa: 0 }),
    onSuccess: () => {
      setMaintIssue("");
      onOk("Maintenance log recorded.");
      void queryClient.invalidateQueries({ queryKey: ["operations", "assets", schoolId] });
    },
    onError: onErr,
  });

  const routeMut = useMutation({
    mutationFn: () =>
      createTransportRoute(schoolId!, {
        route_name: routeName,
        vehicle_no: vehicleNo,
        driver_name: driverName,
      }),
    onSuccess: (r) => {
      setRouteName("");
      setVehicleNo("");
      setDriverName("");
      setRiderRouteId(r.id);
      onOk("Transport route created.");
      void queryClient.invalidateQueries({ queryKey: ["operations", "routes", schoolId] });
    },
    onError: onErr,
  });

  const riderMut = useMutation({
    mutationFn: () =>
      assignTransportRider(schoolId!, {
        route_id: riderRouteId,
        student_id: riderStudentId,
        stop_name: riderStop,
        starts_on: new Date().toISOString().slice(0, 10),
      }),
    onSuccess: () => {
      setRiderStop("");
      onOk("Student assigned to transport route.");
    },
    onError: onErr,
  });

  const pickupMut = useMutation({
    mutationFn: () =>
      createPickupGrant(schoolId!, {
        student_id: pickupStudentId,
        authorized_person_name: pickupPerson,
        relationship: pickupRel,
        expires_at: new Date(Date.now() + 86400_000).toISOString(),
      }),
    onSuccess: (g) => {
      setPickupPerson("");
      setHandoverGrantId(g.id);
      onOk(`Pickup grant issued (ID: ${g.id}).`);
    },
    onError: onErr,
  });

  const handoverMut = useMutation({
    mutationFn: () => recordPickupHandover(schoolId!, handoverGrantId, true),
    onSuccess: () => onOk("Pickup handover verified and recorded."),
    onError: onErr,
  });

  const checkInMut = useMutation({
    mutationFn: () => checkInVisitor(schoolId!, { visitor_name: visitorName, purpose: visitorPurpose }),
    onSuccess: () => {
      setVisitorName("");
      setVisitorPurpose("");
      onOk("Visitor checked in.");
      void queryClient.invalidateQueries({ queryKey: ["operations", "visitors", schoolId] });
    },
    onError: onErr,
  });

  const checkOutMut = useMutation({
    mutationFn: (visitorId: string) => checkOutVisitor(schoolId!, visitorId),
    onSuccess: () => {
      onOk("Visitor checked out.");
      void queryClient.invalidateQueries({ queryKey: ["operations", "visitors", schoolId] });
    },
    onError: onErr,
  });

  if (!schoolId) {
    return (
      <main className="mx-auto max-w-6xl px-4 py-8">
        <p className="text-sm text-slate-600">Select an active school context to view School Operations.</p>
      </main>
    );
  }

  const students = studentsQuery.data?.items ?? [];
  const rooms = roomsQuery.data ?? [];

  return (
    <main className="mx-auto max-w-6xl space-y-6 px-4 py-6 sm:py-8">
      <header className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <h1 className="text-xl font-semibold text-slate-900">
          Library, Stock, Assets, Transport, Pickup &amp; Visitors
        </h1>
        <p className="text-sm text-slate-600">
          Full school operations across library loans, room stock transfers, asset repairs, transport routes, pickup grants, and visitor desk.
        </p>
      </header>

      {error ? (
        <div role="alert" className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2.5 text-sm text-rose-900">
          {error}
        </div>
      ) : null}
      {banner ? (
        <div role="status" className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2.5 text-sm text-emerald-900">
          {banner}
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        {/* 1. Library */}
        <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Library Catalogue &amp; Loans</h2>
          <div className="grid grid-cols-2 gap-2">
            <input placeholder="Book title" value={bookTitle} onChange={(e) => setBookTitle(e.target.value)} className="rounded border border-slate-300 px-2.5 py-1.5 text-xs" />
            <input placeholder="Author" value={bookAuthor} onChange={(e) => setBookAuthor(e.target.value)} className="rounded border border-slate-300 px-2.5 py-1.5 text-xs" />
            <button type="button" onClick={() => titleMut.mutate()} disabled={!bookTitle || !bookAuthor} className="col-span-2 rounded bg-slate-900 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50">
              Add Book Title
            </button>
          </div>
          <div className="grid grid-cols-2 gap-2 border-t border-slate-100 pt-2">
            <input placeholder="Title ID" value={lastTitleId} onChange={(e) => setLastTitleId(e.target.value)} className="rounded border border-slate-300 px-2.5 py-1.5 text-xs" />
            <input placeholder="Copy Barcode" value={barcode} onChange={(e) => setBarcode(e.target.value)} className="rounded border border-slate-300 px-2.5 py-1.5 text-xs" />
            <button type="button" onClick={() => copyMut.mutate()} disabled={!lastTitleId || !barcode} className="col-span-2 rounded border border-slate-300 px-3 py-1.5 text-xs font-medium text-slate-800 disabled:opacity-50">
              Add Copy
            </button>
          </div>
          <div className="grid grid-cols-2 gap-2 border-t border-slate-100 pt-2">
            <select value={loanCopyId} onChange={(e) => setLoanCopyId(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5 text-xs">
              <option value="">Select copy...</option>
              {(copiesQuery.data ?? []).map((c) => (
                <option key={c.id} value={c.id}>{c.barcode} ({c.status})</option>
              ))}
            </select>
            <select value={loanStudentId} onChange={(e) => setLoanStudentId(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5 text-xs">
              <option value="">Select student...</option>
              {students.map((st) => (
                <option key={st.id} value={st.id}>{st.full_name}</option>
              ))}
            </select>
            <button type="button" onClick={() => loanMut.mutate()} disabled={!loanCopyId || !loanStudentId} className="rounded bg-emerald-700 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50">
              Issue Loan
            </button>
            <div className="flex gap-1">
              <input placeholder="Loan ID to return" value={returnLoanId} onChange={(e) => setReturnLoanId(e.target.value)} className="w-full rounded border border-slate-300 px-2 py-1.5 text-xs" />
              <button type="button" onClick={() => returnMut.mutate()} disabled={!returnLoanId} className="rounded border border-slate-300 px-2.5 py-1.5 text-xs font-medium">
                Return
              </button>
            </div>
          </div>
        </section>

        {/* 2. Stock & Assets */}
        <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Stock &amp; Asset Maintenance</h2>
          <div className="grid grid-cols-2 gap-2">
            <input placeholder="Stock name" value={stockName} onChange={(e) => setStockName(e.target.value)} className="rounded border border-slate-300 px-2.5 py-1.5 text-xs" />
            <input placeholder="Category" value={stockCategory} onChange={(e) => setStockCategory(e.target.value)} className="rounded border border-slate-300 px-2.5 py-1.5 text-xs" />
            <select value={stockRoomId} onChange={(e) => setStockRoomId(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5 text-xs">
              <option value="">Select room...</option>
              {rooms.map((r) => (
                <option key={r.id} value={r.id}>{r.name}</option>
              ))}
            </select>
            <input type="number" min={0} placeholder="Qty" value={stockQty} onChange={(e) => setStockQty(e.target.value)} className="rounded border border-slate-300 px-2.5 py-1.5 text-xs" />
            <button type="button" onClick={() => stockMut.mutate()} disabled={!stockName || !stockRoomId} className="col-span-2 rounded bg-slate-900 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50">
              Register Stock Item
            </button>
          </div>
          <div className="grid grid-cols-2 gap-2 border-t border-slate-100 pt-2">
            <select value={transferItemId} onChange={(e) => setTransferItemId(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5 text-xs">
              <option value="">Item to transfer...</option>
              {(stockQuery.data ?? []).map((s) => (
                <option key={s.id} value={s.id}>{s.name} ({s.total_quantity})</option>
              ))}
            </select>
            <select value={transferToRoomId} onChange={(e) => setTransferToRoomId(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5 text-xs">
              <option value="">Destination room...</option>
              {rooms.map((r) => (
                <option key={r.id} value={r.id}>{r.name}</option>
              ))}
            </select>
            <button type="button" onClick={() => transferMut.mutate()} disabled={!transferItemId || !stockRoomId || !transferToRoomId} className="col-span-2 rounded border border-slate-300 px-3 py-1.5 text-xs font-medium">
              Transfer 1 Unit
            </button>
          </div>
          <div className="grid grid-cols-2 gap-2 border-t border-slate-100 pt-2">
            <input placeholder="Asset tag" value={assetTag} onChange={(e) => setAssetTag(e.target.value)} className="rounded border border-slate-300 px-2.5 py-1.5 text-xs" />
            <input placeholder="Asset name" value={assetName} onChange={(e) => setAssetName(e.target.value)} className="rounded border border-slate-300 px-2.5 py-1.5 text-xs" />
            <button type="button" onClick={() => assetMut.mutate()} disabled={!assetTag || !assetName} className="col-span-2 rounded bg-emerald-700 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50">
              Register Asset
            </button>
            <select value={maintAssetId} onChange={(e) => setMaintAssetId(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5 text-xs">
              <option value="">Asset for repair...</option>
              {(assetsQuery.data ?? []).map((a) => (
                <option key={a.id} value={a.id}>{a.asset_tag} • {a.name}</option>
              ))}
            </select>
            <input placeholder="Maintenance issue" value={maintIssue} onChange={(e) => setMaintIssue(e.target.value)} className="rounded border border-slate-300 px-2.5 py-1.5 text-xs" />
            <button type="button" onClick={() => maintMut.mutate()} disabled={!maintAssetId || !maintIssue} className="col-span-2 rounded border border-slate-300 px-3 py-1.5 text-xs font-medium">
              Log Asset Maintenance
            </button>
          </div>
        </section>

        {/* 3. Transport & Pickup */}
        <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Transport &amp; Authorised Pickup</h2>
          <div className="grid grid-cols-3 gap-2">
            <input placeholder="Route name" value={routeName} onChange={(e) => setRouteName(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5 text-xs" />
            <input placeholder="Vehicle #" value={vehicleNo} onChange={(e) => setVehicleNo(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5 text-xs" />
            <input placeholder="Driver name" value={driverName} onChange={(e) => setDriverName(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5 text-xs" />
            <button type="button" onClick={() => routeMut.mutate()} disabled={!routeName || !vehicleNo || !driverName} className="col-span-3 rounded bg-slate-900 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50">
              Create Transport Route
            </button>
          </div>
          <div className="grid grid-cols-3 gap-2 border-t border-slate-100 pt-2">
            <select value={riderRouteId} onChange={(e) => setRiderRouteId(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5 text-xs">
              <option value="">Route...</option>
              {(routesQuery.data ?? []).map((r) => (
                <option key={r.id} value={r.id}>{r.route_name}</option>
              ))}
            </select>
            <select value={riderStudentId} onChange={(e) => setRiderStudentId(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5 text-xs">
              <option value="">Student...</option>
              {students.map((st) => (
                <option key={st.id} value={st.id}>{st.full_name}</option>
              ))}
            </select>
            <input placeholder="Stop name" value={riderStop} onChange={(e) => setRiderStop(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5 text-xs" />
            <button type="button" onClick={() => riderMut.mutate()} disabled={!riderRouteId || !riderStudentId || !riderStop} className="col-span-3 rounded border border-slate-300 px-3 py-1.5 text-xs font-medium">
              Assign Student Rider
            </button>
          </div>
          <div className="grid grid-cols-3 gap-2 border-t border-slate-100 pt-2">
            <select value={pickupStudentId} onChange={(e) => setPickupStudentId(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5 text-xs">
              <option value="">Student...</option>
              {students.map((st) => (
                <option key={st.id} value={st.id}>{st.full_name}</option>
              ))}
            </select>
            <input placeholder="Pickup person" value={pickupPerson} onChange={(e) => setPickupPerson(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5 text-xs" />
            <input placeholder="Relation" value={pickupRel} onChange={(e) => setPickupRel(e.target.value)} className="rounded border border-slate-300 px-2 py-1.5 text-xs" />
            <button type="button" onClick={() => pickupMut.mutate()} disabled={!pickupStudentId || !pickupPerson} className="col-span-2 rounded bg-emerald-700 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50">
              Grant Pickup
            </button>
            <button type="button" onClick={() => handoverMut.mutate()} disabled={!handoverGrantId} className="rounded border border-slate-300 px-2 py-1.5 text-xs font-medium disabled:opacity-50">
              Handover
            </button>
          </div>
        </section>

        {/* 4. Visitors */}
        <section className="space-y-3 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
          <h2 className="text-base font-semibold text-slate-900">Visitor Register</h2>
          <div className="grid grid-cols-2 gap-2">
            <input placeholder="Visitor name" value={visitorName} onChange={(e) => setVisitorName(e.target.value)} className="rounded border border-slate-300 px-2.5 py-1.5 text-xs" />
            <input placeholder="Purpose of visit" value={visitorPurpose} onChange={(e) => setVisitorPurpose(e.target.value)} className="rounded border border-slate-300 px-2.5 py-1.5 text-xs" />
            <button type="button" onClick={() => checkInMut.mutate()} disabled={!visitorName || !visitorPurpose} className="col-span-2 rounded bg-slate-900 px-3 py-1.5 text-xs font-medium text-white disabled:opacity-50">
              Check In Visitor
            </button>
          </div>
          <ul className="space-y-1.5 text-xs">
            {(visitorsQuery.data ?? []).map((v) => (
              <li key={v.id} className="flex items-center justify-between rounded bg-slate-50 px-3 py-1.5">
                <span><strong>{v.visitor_name}</strong> — {v.purpose}</span>
                {!v.checked_out_at ? (
                  <button type="button" onClick={() => checkOutMut.mutate(v.id)} className="rounded border border-slate-300 bg-white px-2 py-0.5 text-[11px] font-medium">
                    Check Out
                  </button>
                ) : (
                  <span className="text-slate-500">Checked out</span>
                )}
              </li>
            ))}
          </ul>
        </section>
      </div>
    </main>
  );
}

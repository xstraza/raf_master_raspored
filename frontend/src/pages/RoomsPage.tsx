import { useState } from "react";

import { api, type Room } from "../api";
import { Checkbox, DeleteDialog, Field, FormDialog, LoadedList, PageHeading, RowActions, numberOrNull } from "../components";
import { s } from "../strings";
import { useLoad } from "../useLoad";

function sortedUnique(values: string[]): string[] {
  return [...new Set(values)].sort((a, b) => a.localeCompare(b, "sr-Latn"));
}

/** Tip i oprema su slobodan tekst, a forma nudi vrednosti koje već postoje kod učionica. */
function RoomForm({
  room,
  rooms,
  onClose,
  onSaved,
}: {
  room: Room | null;
  rooms: Room[];
  onClose: () => void;
  onSaved: () => void;
}) {
  const [name, setName] = useState(room?.name ?? "");
  const [capacity, setCapacity] = useState(room?.capacity ?? null);
  const [roomType, setRoomType] = useState(room?.room_type ?? "");
  const [equipment, setEquipment] = useState(room?.equipment ?? []);
  const [newEquipment, setNewEquipment] = useState("");
  const knownTypes = sortedUnique(rooms.flatMap((other) => (other.room_type ? [other.room_type] : [])));
  const knownEquipment = sortedUnique(rooms.flatMap((other) => other.equipment));

  async function save() {
    const input = {
      name,
      capacity,
      room_type: roomType,
      equipment: [...equipment, ...newEquipment.split(",")],
    };
    if (room) await api.updateRoom(room.id, input);
    else await api.createRoom(input);
    onSaved();
  }

  return (
    <FormDialog title={room ? s.rooms.edit : s.rooms.add} onSave={save} onClose={onClose}>
      <Field label={s.rooms.name}>
        <input value={name} onChange={(event) => setName(event.target.value)} required maxLength={100} autoFocus />
      </Field>
      <Field label={s.rooms.capacity}>
        <input
          type="number"
          min={1}
          value={capacity ?? ""}
          onChange={(event) => setCapacity(numberOrNull(event.target.value))}
        />
      </Field>
      <Field label={s.rooms.roomType}>
        <input
          value={roomType}
          onChange={(event) => setRoomType(event.target.value)}
          maxLength={50}
          list="room-types"
        />
        <datalist id="room-types">
          {knownTypes.map((type) => (
            <option key={type} value={type} />
          ))}
        </datalist>
      </Field>
      <Field label={s.rooms.newEquipment}>
        <input value={newEquipment} onChange={(event) => setNewEquipment(event.target.value)} />
      </Field>
      {knownEquipment.length > 0 && (
        <fieldset className="wide">
          <legend>{s.rooms.equipment}</legend>
          {knownEquipment.map((item) => (
            <Checkbox
              key={item}
              label={item}
              checked={equipment.includes(item)}
              onChange={(checked) =>
                setEquipment(checked ? [...equipment, item] : equipment.filter((other) => other !== item))
              }
            />
          ))}
        </fieldset>
      )}
    </FormDialog>
  );
}

export default function RoomsPage() {
  const rooms = useLoad(api.rooms, []);
  const [editing, setEditing] = useState<Room | "new" | null>(null);
  const [deleting, setDeleting] = useState<Room | null>(null);

  return (
    <>
      <PageHeading title={s.rooms.title} onAdd={() => setEditing("new")} />
      <LoadedList state={rooms} empty={s.noData}>
        {(items) => (
          <>
            <p className="count">{s.shown(items.length)}</p>
            <table>
              <thead>
                <tr>
                  <th>{s.rooms.name}</th>
                  <th className="number">{s.rooms.capacity}</th>
                  <th>{s.rooms.roomType}</th>
                  <th>{s.rooms.equipment}</th>
                  <th />
                </tr>
              </thead>
              <tbody>
                {items.map((room) => (
                  <tr key={room.id}>
                    <td>{room.name}</td>
                    <td className="number">{room.capacity}</td>
                    <td>{room.room_type}</td>
                    <td>{room.equipment.join(", ")}</td>
                    <RowActions onEdit={() => setEditing(room)} onDelete={() => setDeleting(room)} />
                  </tr>
                ))}
              </tbody>
            </table>
          </>
        )}
      </LoadedList>
      {editing && (
        <RoomForm
          room={editing === "new" ? null : editing}
          rooms={rooms.data ?? []}
          onClose={() => setEditing(null)}
          onSaved={() => {
            setEditing(null);
            rooms.reload();
          }}
        />
      )}
      {deleting && (
        <DeleteDialog
          question={s.rooms.confirmDelete(deleting.name)}
          onDelete={async () => {
            await api.deleteRoom(deleting.id);
            setDeleting(null);
            rooms.reload();
          }}
          onClose={() => setDeleting(null)}
        />
      )}
    </>
  );
}

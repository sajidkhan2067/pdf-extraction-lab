using ACadSharp.Entities;
using CSMath;

static class NativeContext {
    private static double[] Point(XYZ value) => [value.X, value.Y, value.Z];
    private static double Degrees(double radians) => radians * 180 / Math.PI;

    public static Dictionary<string, object> Capture(Entity entity) {
        var values = new Dictionary<string, object> {
            ["layer"] = entity.Layer.Name, ["invisible"] = entity.IsInvisible ? 1 : 0
        };
        switch (entity) {
            case MText multi:
                values["insert"] = Point(multi.InsertPoint);
                values["char_height"] = multi.Height;
                values["extrusion"] = Point(multi.Normal);
                values["text_direction"] = Point(multi.AlignmentPoint);
                values["attachment_point"] = (int)multi.AttachmentPoint;
                values["width"] = multi.RectangleWidth;
                break;
            case TextEntity text:
                values["insert"] = Point(text.InsertPoint);
                values["height"] = text.Height;
                values["rotation"] = Degrees(text.Rotation);
                values["extrusion"] = Point(text.Normal);
                if (text is AttributeBase attribute) values["flags"] = (int)attribute.Flags;
                break;
            case Line line:
                values["start"] = Point(line.StartPoint);
                values["end"] = Point(line.EndPoint);
                break;
            case Insert insert:
                values["insert"] = Point(insert.InsertPoint);
                values["extrusion"] = Point(insert.Normal);
                values["rotation"] = Degrees(insert.Rotation);
                values["xscale"] = insert.XScale;
                values["yscale"] = insert.YScale;
                values["zscale"] = insert.ZScale;
                values["row_count"] = (int)insert.RowCount;
                values["column_count"] = (int)insert.ColumnCount;
                values["row_spacing"] = insert.RowSpacing;
                values["column_spacing"] = insert.ColumnSpacing;
                values["name"] = insert.Block.Name;
                break;
            case Viewport viewport:
                values["center"] = Point(viewport.Center);
                values["width"] = viewport.Width;
                values["height"] = viewport.Height;
                values["status"] = (int)viewport.ActiveStatus;
                values["flags"] = (int)viewport.Status;
                values["view_center_point"] = new double[] { viewport.ViewCenter.X, viewport.ViewCenter.Y };
                values["view_direction_vector"] = Point(viewport.ViewDirection);
                values["view_target_point"] = Point(viewport.ViewTarget);
                values["view_height"] = viewport.ViewHeight;
                values["view_twist_angle"] = Degrees(viewport.TwistAngle);
                break;
        }
        return values;
    }
}

// A hand-written HUD that builds its widgets in code (example for Tools > Convert Script to .layout)
class DMN_AmmoHud : SCR_InfoDisplay
{
	protected const string ICON_SET = "{3262679C50EF4F01}UI/Textures/Icons/icons_wrapperUI.imageset";
	protected const int PANEL_W = 320;

	protected PanelWidget m_wPanel;
	protected TextWidget m_wAmmoText;
	protected TextWidget m_wWeaponName;
	protected ImageWidget m_wAmmoIcon;
	protected VerticalLayoutWidget m_wKillFeed;
	protected ProgressBarWidget m_wHealth;

	override event void OnStartDraw(IEntity owner)
	{
		super.OnStartDraw(owner);
		WorkspaceWidget workspace = GetGame().GetWorkspace();

		// background panel in the bottom-right corner
		m_wPanel = PanelWidget.Cast(workspace.CreateWidget(WidgetType.PanelWidgetTypeID, WidgetFlags.VISIBLE, Color.FromRGBA(0, 0, 0, 160), 0, m_wRoot));
		FrameSlot.SetAnchorMin(m_wPanel, 1, 1);
		FrameSlot.SetAnchorMax(m_wPanel, 1, 1);
		FrameSlot.SetAlignment(m_wPanel, 1, 1);
		FrameSlot.SetPos(m_wPanel, -40, -40);
		FrameSlot.SetSize(m_wPanel, PANEL_W, 110);
		m_wPanel.SetName("AmmoPanel");

		m_wWeaponName = TextWidget.Cast(workspace.CreateWidget(WidgetType.TextWidgetTypeID, WidgetFlags.VISIBLE, Color.FromInt(Color.WHITE), 0, m_wPanel));
		FrameSlot.SetPos(m_wWeaponName, 16, 10);
		FrameSlot.SetSize(m_wWeaponName, PANEL_W - 32, 30);
		m_wWeaponName.SetText("M16A2");
		m_wWeaponName.SetExactFontSize(20);

		m_wAmmoText = TextWidget.Cast(workspace.CreateWidget(WidgetType.TextWidgetTypeID, WidgetFlags.VISIBLE, Color.FromRGBA(255, 200, 80, 255), 0, m_wPanel));
		FrameSlot.SetPos(m_wAmmoText, 70, 45);
		FrameSlot.SetSize(m_wAmmoText, 200, 50);
		m_wAmmoText.SetText("30 / 120");
		m_wAmmoText.SetExactFontSize(40);

		m_wAmmoIcon = ImageWidget.Cast(workspace.CreateWidget(WidgetType.ImageWidgetTypeID, WidgetFlags.VISIBLE, Color.FromInt(Color.WHITE), 0, m_wPanel));
		FrameSlot.SetPos(m_wAmmoIcon, 16, 50);
		FrameSlot.SetSize(m_wAmmoIcon, 40, 40);
		m_wAmmoIcon.LoadImageFromSet(0, ICON_SET, "ammo");

		// health bar along the bottom edge (stretches with the screen)
		m_wHealth = ProgressBarWidget.Cast(workspace.CreateWidget(WidgetType.ProgressBarWidgetTypeID, WidgetFlags.VISIBLE, Color.FromRGBA(80, 200, 80, 255), 0, m_wRoot));
		FrameSlot.SetAnchorMin(m_wHealth, 0, 1);
		FrameSlot.SetAnchorMax(m_wHealth, 1, 1);
		FrameSlot.SetOffsets(m_wHealth, 400, -24, 400, 12);
		m_wHealth.SetName("HealthBar");

		// kill feed list in the top-right corner
		m_wKillFeed = VerticalLayoutWidget.Cast(workspace.CreateWidget(WidgetType.VerticalLayoutWidgetTypeID, WidgetFlags.VISIBLE, Color.FromInt(Color.WHITE), 0, m_wRoot));
		FrameSlot.SetAnchorMin(m_wKillFeed, 1, 0);
		FrameSlot.SetAnchorMax(m_wKillFeed, 1, 0);
		FrameSlot.SetAlignment(m_wKillFeed, 1, 0);
		FrameSlot.SetPos(m_wKillFeed, -40, 40);
		FrameSlot.SetSize(m_wKillFeed, 400, 200);
		for (int i = 0; i < 5; i++)
		{
			TextWidget line = TextWidget.Cast(workspace.CreateWidget(WidgetType.TextWidgetTypeID, WidgetFlags.VISIBLE, Color.FromInt(Color.WHITE), 0, m_wKillFeed));
			LayoutSlot.SetHorizontalAlign(line, LayoutHorizontalAlign.Right);
			LayoutSlot.SetPadding(line, 0, 2, 0, 2);
			line.SetText("Player " + i + " killed Bot");
			line.SetExactFontSize(18);
		}
	}
}
